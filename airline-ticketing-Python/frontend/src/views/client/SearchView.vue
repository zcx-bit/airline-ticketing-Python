<template>
  <section class="page-section">
    <div class="card-surface">
      <div class="section-header">
        <div>
          <h1>航班搜索</h1>
          <p>支持按出发地、目的地、日期快速查询；预订时再进入报价与库存锁定链路。</p>
        </div>
        <div class="pill-meta" v-if="searchMeta?.cache">
          <span>缓存：{{ searchMeta.cache.hit ? '命中' : '回源' }}</span>
          <span>热度：{{ searchMeta.demand_signals?.route_day_searches || 0 }}</span>
        </div>
      </div>
      <FlightSearchForm v-model:model-value="searchForm" :airports="airports" submit-text="重新搜索" @submit="handleSearch" />
    </div>
  </section>

  <section class="page-section">
    <div class="section-header">
      <div>
        <h2>搜索结果</h2>
        <p>{{ flights.length ? `共找到 ${flights.length} 个可展示航班实例` : '当前没有可展示航班' }}</p>
      </div>
    </div>

    <div v-if="quickOffer" class="card-surface quick-quote-panel">
      <div class="section-header">
        <div>
          <h3>快速报价预览</h3>
          <p>这里用于用户点击后立即感知价格动态，真正预订会进入确认页。</p>
        </div>
        <button class="button button-secondary" @click="quickOffer = null">收起</button>
      </div>
      <OfferSummaryCard :offer="quickOffer" />
    </div>

    <div v-if="loading" class="card-surface skeleton-block">正在查询航班，请稍候…</div>
    <div v-else-if="!flights.length" class="card-surface">
      <EmptyState title="没有找到匹配的航班" description="可以换一个日期，或者先从首页热门航线进入。" button-text="返回首页" @action="() => navigate('/')" />
    </div>
    <div v-else class="flight-results">
      <FlightResultCard v-for="flight in flights" :key="flight.flight_instance_id" :flight="flight" @book="goBooking" @quote="handleQuickQuote" />
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import FlightSearchForm from '../../components/client/FlightSearchForm.vue'
import FlightResultCard from '../../components/client/FlightResultCard.vue'
import OfferSummaryCard from '../../components/client/OfferSummaryCard.vue'
import EmptyState from '../../components/client/EmptyState.vue'
import { searchFlights } from '../../api/shopping'
import { createOfferQuote } from '../../api/offers'
import { getLanding } from '../../api/home'
import { useBookingStore } from '../../stores/booking'
import { useNoticeStore } from '../../stores/notice'
import { navigate, useRouteState } from '../../router'

const booking = useBookingStore()
const notices = useNoticeStore()
const routeState = useRouteState()

const loading = ref(false)
const quickOffer = ref(null)
const searchForm = reactive({
  ...booking.defaultSearchParams,
  ...booking.state.searchParams,
  ...routeState.query
})

const airports = computed(() => booking.state.landing?.airports || [])
const flights = computed(() => booking.state.searchResults)
const searchMeta = computed(() => booking.state.latestSearchMeta)

async function ensureLanding() {
  if (booking.state.landing) return
  try {
    booking.setLanding(await getLanding())
  } catch (error) {
    notices.error('机场数据加载失败', error.message)
  }
}

async function handleSearch(payload = { ...searchForm }) {
  if (!payload.origin || !payload.destination) {
    notices.error('请先选择出发地与目的地')
    return
  }
  if (payload.origin === payload.destination) {
    notices.error('出发地与目的地不能相同')
    return
  }
  if (!payload.departure_date) {
    notices.error('请先选择出发日期')
    return
  }
  loading.value = true
  quickOffer.value = null
  booking.setSearch(payload)
  try {
    const response = await searchFlights({
      origin: payload.origin,
      destination: payload.destination,
      departure_date: payload.departure_date,
      page: 1,
      page_size: 20,
      sort: 'departure_time'
    })
    booking.setSearchResults(response.items || [], response.meta || null)
    navigate('/search', { query: payload, replace: true })
  } catch (error) {
    booking.setSearchResults([], null)
    notices.error('航班搜索失败', error.message)
  } finally {
    loading.value = false
  }
}

async function handleQuickQuote(flight) {
  booking.selectFlight(flight)
  booking.setBookingDraft({
    flight_instance_id: flight.flight_instance_id,
    cabin_class: searchForm.cabin_class,
    adult_count: searchForm.adult_count,
    child_count: searchForm.child_count,
    infant_count: searchForm.infant_count,
    checked_baggage_pieces: searchForm.checked_baggage_pieces,
    include_seat_selection: searchForm.include_seat_selection
  })
  try {
    quickOffer.value = await createOfferQuote({
      flight_instance_id: flight.flight_instance_id,
      cabin_class: searchForm.cabin_class,
      adult_count: searchForm.adult_count,
      child_count: searchForm.child_count,
      infant_count: searchForm.infant_count,
      checked_baggage_pieces: searchForm.checked_baggage_pieces,
      include_seat_selection: searchForm.include_seat_selection
    })
  } catch (error) {
    notices.error('报价失败', error.message)
  }
}

function goBooking(flight) {
  booking.selectFlight(flight)
  booking.setBookingDraft({
    flight_instance_id: flight.flight_instance_id,
    cabin_class: searchForm.cabin_class,
    adult_count: searchForm.adult_count,
    child_count: searchForm.child_count,
    infant_count: searchForm.infant_count,
    checked_baggage_pieces: searchForm.checked_baggage_pieces,
    include_seat_selection: searchForm.include_seat_selection
  })
  navigate('/booking/confirm')
}

onMounted(async () => {
  await ensureLanding()
  if (searchForm.origin && searchForm.destination && searchForm.departure_date) {
    await handleSearch({ ...searchForm })
  }
})
</script>
