<template>
  <section class="page-section stack-column">
    <div class="card-surface stack-column">
      <div class="section-header">
        <div>
          <p class="eyebrow">改签</p>
          <h1>为现有订单挑选一个新的航班</h1>
          <p>先确认原订单是否仍可改签，再搜索替代航班、生成新报价与新 Hold，最后提交 change request。</p>
        </div>
      </div>

      <div v-if="orderSummary" class="detail-grid detail-grid--wide">
        <div class="detail-card"><span class="info-label">原订单</span><strong>{{ orderSummary.order.order_no }}</strong></div>
        <div class="detail-card"><span class="info-label">原航班</span><strong>{{ orderSummary.display.flight_display }}</strong></div>
        <div class="detail-card"><span class="info-label">原航线</span><strong>{{ orderSummary.display.route }}</strong></div>
        <div class="detail-card"><span class="info-label">状态</span><strong>{{ orderSummary.order.status_display }}</strong></div>
      </div>
      <div v-if="orderSummary && !orderSummary.available_actions.can_change" class="helper-card">
        <strong>当前订单不满足自助改签条件</strong>
        <p>通常是因为订单状态不允许、旅客已值机，或没有有效票可改签。</p>
      </div>
    </div>

    <div class="card-surface">
      <div class="section-header compact">
        <div>
          <h2>Step 1：搜索新航班</h2>
          <p>搜索条件默认继承当前 booking draft，你可以直接调整日期和舱位再搜。</p>
        </div>
      </div>
      <FlightSearchForm v-model:model-value="searchForm" :airports="airports" submit-text="搜索改签航班" @submit="searchAlternativeFlights" />
    </div>

    <div class="two-column-layout no-padding-top booking-layout">
      <div class="card-surface stack-column">
        <div class="section-header compact">
          <div>
            <h2>Step 2：选择新的航班与报价</h2>
            <p>点击任意航班会立即生成新的 Offer 与 Hold。</p>
          </div>
          <span class="status-pill">{{ alternatives.length }} 条结果</span>
        </div>
        <div v-if="!alternatives.length" class="empty-state compact-empty">
          <strong>还没有改签候选航班</strong>
          <p>先搜索新航班，再在结果中挑一个最合适的方案。</p>
        </div>
        <div v-else class="flight-results compact-results">
          <FlightResultCard v-for="flight in alternatives" :key="flight.flight_instance_id" :flight="flight" @quote="prepareChangeQuote" @book="prepareChangeQuote" />
        </div>
      </div>

      <div class="stack-column">
        <OfferSummaryCard :offer="newOffer" />
        <div class="card-surface stack-column" v-if="changeQuotePayload">
          <div class="section-header compact">
            <div>
              <h2>Step 3：改签结算</h2>
              <p>这里展示 change quote 的补差价 / 手续费结果，只有生成了新的 Hold 才允许提交。</p>
            </div>
          </div>
          <div class="detail-grid detail-grid--compact">
            <div class="detail-card"><span class="info-label">服务费</span><strong>{{ changeQuotePayload.currency }} {{ changeQuotePayload.fee_amount }}</strong></div>
            <div class="detail-card"><span class="info-label">票价差</span><strong>{{ changeQuotePayload.currency }} {{ changeQuotePayload.fare_difference_amount }}</strong></div>
            <div class="detail-card"><span class="info-label">补收金额</span><strong>{{ changeQuotePayload.currency }} {{ changeQuotePayload.additional_collection_amount }}</strong></div>
            <div class="detail-card"><span class="info-label">新 Hold</span><strong>{{ newHold?.hold_id || '尚未生成' }}</strong></div>
          </div>
          <pre>{{ pretty(changeQuotePayload) }}</pre>
          <div class="button-row">
            <button class="button button-primary" :disabled="!newHold" @click="submitChangeRequest">确认改签到此新航班</button>
            <button class="button button-secondary" @click="resetChangePlan">重置本次改签计划</button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import FlightSearchForm from '../../components/client/FlightSearchForm.vue'
import FlightResultCard from '../../components/client/FlightResultCard.vue'
import OfferSummaryCard from '../../components/client/OfferSummaryCard.vue'
import { getLanding } from '../../api/home'
import { createHold } from '../../api/holds'
import { createOfferQuote } from '../../api/offers'
import { getOrderSummary } from '../../api/orders'
import { searchFlights } from '../../api/shopping'
import { quoteChange, submitChange } from '../../api/servicing'
import { navigate, useRouteState } from '../../router'
import { useBookingStore } from '../../stores/booking'
import { useNoticeStore } from '../../stores/notice'
import { makeIdempotencyKey } from '../../utils/formatters'

const notices = useNoticeStore()
const booking = useBookingStore()
const routeState = useRouteState()

const searchForm = reactive({ ...booking.defaultSearchParams, ...booking.state.searchParams })
const alternatives = ref([])
const newOffer = ref(null)
const newHold = ref(null)
const changeQuotePayload = ref(null)
const orderSummary = ref(null)

const airports = computed(() => booking.state.landing?.airports || [])
const pretty = (value) => JSON.stringify(value, null, 2)

async function ensureLanding() {
  if (booking.state.landing) return
  booking.setLanding(await getLanding())
}

async function loadOrderSummary() {
  orderSummary.value = await getOrderSummary(routeState.params.orderNo)
}

function resetChangePlan() {
  newOffer.value = null
  newHold.value = null
  changeQuotePayload.value = null
}

async function searchAlternativeFlights(payload) {
  try {
    const response = await searchFlights({
      origin: payload.origin,
      destination: payload.destination,
      departure_date: payload.departure_date,
      page: 1,
      page_size: 10,
      sort: 'departure_time'
    })
    alternatives.value = response.items || []
    resetChangePlan()
  } catch (error) {
    notices.error('改签搜索失败', error.message)
  }
}

async function prepareChangeQuote(flight) {
  try {
    newOffer.value = await createOfferQuote({
      flight_instance_id: flight.flight_instance_id,
      cabin_class: searchForm.cabin_class,
      adult_count: searchForm.adult_count,
      child_count: searchForm.child_count,
      infant_count: searchForm.infant_count,
      checked_baggage_pieces: searchForm.checked_baggage_pieces,
      include_seat_selection: searchForm.include_seat_selection
    })
    newHold.value = await createHold(newOffer.value.offer_id)
    changeQuotePayload.value = await quoteChange(routeState.params.orderNo, newOffer.value.offer_id)
    notices.success('改签报价已准备好')
  } catch (error) {
    notices.error('准备改签失败', error.message)
  }
}

async function submitChangeRequest() {
  try {
    const payload = await submitChange(routeState.params.orderNo, {
      new_hold_id: newHold.value.hold_id,
      idempotency_key: makeIdempotencyKey('change')
    })
    const targetOrderNo = payload.service_record?.target_order_no || payload.target_order?.order_no
    notices.success('改签提交成功', targetOrderNo || '')
    if (targetOrderNo) {
      navigate(`/orders/${targetOrderNo}`)
      return
    }
    navigate(`/orders/${routeState.params.orderNo}`)
  } catch (error) {
    notices.error('提交改签失败', error.message)
  }
}

onMounted(async () => {
  try {
    await Promise.all([ensureLanding(), loadOrderSummary()])
  } catch (error) {
    notices.error('页面初始化失败', error.message)
  }
})
</script>
