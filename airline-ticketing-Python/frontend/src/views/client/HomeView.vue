<template>
  <section class="page-section home-hero">
    <div class="hero-copy">
      <p class="eyebrow">航班预订 · 主链路</p>
      <h1>航司直销预订与出行服务</h1>
      <p class="hero-copy__desc">
        围绕 <strong>搜索 → 报价 → Hold → 下单 → 支付 → Journey</strong> 打通端到端链路，实现价格与库存实时联动，并提供值机、选座与行李等出行服务能力。
      </p>
      <div class="hero-stats">
        <div class="hero-stat">
          <strong>{{ landing?.stats?.airport_count || 0 }}</strong>
          <span>机场数据</span>
        </div>
        <div class="hero-stat">
          <strong>{{ landing?.stats?.route_count || 0 }}</strong>
          <span>航线模板</span>
        </div>
        <div class="hero-stat">
          <strong>{{ landing?.stats?.flight_instance_count || 0 }}</strong>
          <span>每日航班实例</span>
        </div>
      </div>
    </div>

    <div class="hero-panel card-surface">
      <h2>立即搜索</h2>
      <FlightSearchForm v-model:model-value="searchForm" :airports="airports" submit-text="查找航班" @submit="handleSearch" />
    </div>
  </section>

  <section class="page-section two-column-layout">
    <div class="card-surface">
      <div class="section-header">
        <div>
          <h2>热门航线</h2>
          <p>把常用线路前置，减少首次使用成本，支持一键带入搜索条件。</p>
        </div>
      </div>
      <div class="route-grid">
        <button v-for="route in landing?.popular_routes || []" :key="route.route_id" class="route-card" @click="applyPopularRoute(route)">
          <strong>{{ route.origin.city || route.origin.iata_code }} → {{ route.destination.city || route.destination.iata_code }}</strong>
          <span>{{ route.origin.iata_code }} / {{ route.destination.iata_code }}</span>
          <small>{{ route.distance_km || '—' }} km</small>
        </button>
      </div>
    </div>

    <div class="card-surface">
      <div class="section-header">
        <div>
          <h2>核心能力</h2>
          <p>动态定价、库存锁定、订单履约与出行服务全链路能力。</p>
        </div>
      </div>
      <div class="feature-stack">
        <article v-for="feature in landing?.features || []" :key="feature.title" class="feature-card">
          <h3>{{ feature.title }}</h3>
          <p>{{ feature.description }}</p>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive } from 'vue'
import FlightSearchForm from '../../components/client/FlightSearchForm.vue'
import { getLanding } from '../../api/home'
import { useBookingStore } from '../../stores/booking'
import { useNoticeStore } from '../../stores/notice'
import { navigate } from '../../router'

const booking = useBookingStore()
const notices = useNoticeStore()

const searchForm = reactive({
  ...booking.defaultSearchParams,
  ...booking.state.searchParams
})

const landing = computed(() => booking.state.landing)
const airports = computed(() => booking.state.landing?.airports || [])

async function loadLanding() {
  try {
    const payload = await getLanding()
    booking.setLanding(payload)
    Object.assign(searchForm, payload.default_search || {})
    Object.assign(searchForm, booking.state.searchParams || {})
  } catch (error) {
    notices.error('首页数据加载失败', error.message)
  }
}

function handleSearch(payload) {
  booking.setSearch(payload)
  navigate('/search', { query: payload })
}

function applyPopularRoute(route) {
  searchForm.origin = route.origin.iata_code
  searchForm.destination = route.destination.iata_code
  booking.setSearch({ ...searchForm })
  navigate('/search', { query: { ...searchForm } })
}

onMounted(loadLanding)
</script>
