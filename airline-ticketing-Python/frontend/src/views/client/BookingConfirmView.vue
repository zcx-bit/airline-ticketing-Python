<template>
  <section class="page-section">
    <div class="section-header">
      <div>
        <p class="eyebrow">确认预订</p>
        <h1>报价、库存锁定与创建订单</h1>
        <p>这一页把“预订前所有高价值动作”集中到一起，和你后端已经做好的 Offer / Hold / Order 完整对齐。</p>
      </div>
    </div>
  </section>

  <section class="page-section two-column-layout booking-layout">
    <div class="card-surface">
      <div v-if="!selectedFlight">
        <EmptyState title="还没有选择航班" description="请先返回搜索结果页选择一个航班，再进入确认预订。" button-text="返回搜索" @action="() => navigate('/search')" />
      </div>
      <template v-else>
        <div class="booking-flight-summary">
          <div>
            <p class="eyebrow">{{ selectedFlight.flight_display }}</p>
            <h2>{{ selectedFlight.origin.city || selectedFlight.origin.name }} → {{ selectedFlight.destination.city || selectedFlight.destination.name }}</h2>
            <p class="subtle">{{ selectedFlight.departure_date }} · {{ selectedFlight.scheduled_departure_time }} - {{ selectedFlight.scheduled_arrival_time }} · {{ selectedFlight.aircraft.code }}</p>
          </div>
          <button class="button button-secondary" @click="navigate('/search')">更换航班</button>
        </div>

        <form class="embedded-form booking-form" @submit.prevent="refreshQuote">
          <div class="form-grid two-col-grid">
            <label>
              舱位
              <select v-model="draft.cabin_class">
                <option value="ECONOMY">经济舱</option>
                <option value="PREMIUM_ECONOMY">高端经济舱</option>
                <option value="BUSINESS">商务舱</option>
                <option value="FIRST">头等舱</option>
              </select>
            </label>
            <label>
              成人
              <input v-model.number="draft.adult_count" type="number" min="1" max="9" />
            </label>
            <label>
              儿童
              <input v-model.number="draft.child_count" type="number" min="0" max="8" />
            </label>
            <label>
              婴儿
              <input v-model.number="draft.infant_count" type="number" min="0" max="4" />
            </label>
            <label>
              托运行李件数
              <input v-model.number="draft.checked_baggage_pieces" type="number" min="0" max="9" />
            </label>
            <label class="inline-check booking-toggle">
              <input v-model="draft.include_seat_selection" type="checkbox" />
              把选座权益打进当前报价
            </label>
          </div>
          <div class="button-row">
            <button class="button button-secondary" type="submit">刷新报价</button>
            <button class="button button-primary" type="button" @click="createHoldFromOffer" :disabled="!offer || creatingHold">
              {{ creatingHold ? '锁定中...' : '锁定库存 Hold' }}
            </button>
          </div>
        </form>

        <div class="card-divider"></div>

        <div class="section-header">
          <div>
            <h3>选择乘机人</h3>
            <p>已选乘机人数需和报价中的“有座旅客人数”一致。系统会先按报价人数自动勾选前几位旅客，你也可以手动调整。</p>
          </div>
          <button class="button button-secondary" @click="loadPassengers">刷新乘机人</button>
        </div>
        <div v-if="!passengers.length" class="helper-card danger-card">
          <strong>还没有可用乘机人</strong>
          <p>请先去乘机人管理页补充数据。</p>
          <button class="button button-secondary" @click="navigate('/profile/passengers')">去管理乘机人</button>
        </div>
        <div v-else class="passenger-select-list">
          <label v-for="item in passengers" :key="item.id" class="check-card">
            <input v-model="selectedPassengerIds" type="checkbox" :value="item.id" />
            <div>
              <strong>{{ item.name }}</strong>
              <p>{{ item.id_card }}</p>
              <small>{{ item.passenger_type }}</small>
            </div>
          </label>
        </div>

        <div v-if="offer" :class="['helper-card', passengerCountMismatch ? 'danger-card' : 'info-card']">
          <strong>乘机人匹配校验</strong>
          <p>
            当前报价需要 <strong>{{ requiredPassengerCount }}</strong> 位有座旅客，已选择
            <strong>{{ selectedPassengerIds.length }}</strong> 位。
          </p>
          <p v-if="selectedPassengerNames.length" class="subtle">当前已选：{{ selectedPassengerNames.join('、') }}</p>
          <p v-if="passengerCountMismatch" class="subtle">请调整为与报价人数一致后再创建订单。</p>
        </div>

        <div v-if="hold" class="helper-card success-card">
          <strong>Hold 已创建</strong>
          <p>hold_id：<span class="mono">{{ hold.hold_id }}</span></p>
          <p>剩余：{{ hold.remaining_seconds }} 秒 · 当前可售 {{ hold.inventory.available }} 座</p>
        </div>

        <div class="button-row top-gap">
          <button class="button button-primary" @click="createOrderFromHold" :disabled="!canCreateOrder">
            {{ creatingOrder ? '下单中...' : '创建订单' }}
          </button>
        </div>
      </template>
    </div>

    <div class="stack-column">
      <OfferSummaryCard :offer="offer" />
      <div class="card-surface" v-if="createdOrder">
        <div class="section-header">
          <div>
            <h3>订单已创建</h3>
            <p>你可以直接进入支付页，也可以回订单详情继续查看。</p>
          </div>
        </div>
        <p><strong>订单号：</strong><span class="mono">{{ createdOrder.order_no }}</span></p>
        <p><strong>状态：</strong>{{ createdOrder.status_display }}</p>
        <div class="button-row">
          <button class="button button-primary" @click="navigate(`/booking/pay/${createdOrder.order_no}`)">立即支付</button>
          <button class="button button-secondary" @click="navigate(`/orders/${createdOrder.order_no}`)">查看详情</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import OfferSummaryCard from '../../components/client/OfferSummaryCard.vue'
import EmptyState from '../../components/client/EmptyState.vue'
import { createOfferQuote, getOffer } from '../../api/offers'
import { createHold, getHold } from '../../api/holds'
import { createOrder } from '../../api/orders'
import { listPassengers } from '../../api/member'
import { useAuthStore } from '../../stores/auth'
import { useBookingStore } from '../../stores/booking'
import { useNoticeStore } from '../../stores/notice'
import { makeIdempotencyKey } from '../../utils/formatters'
import { navigate } from '../../router'

const auth = useAuthStore()
const booking = useBookingStore()
const notices = useNoticeStore()

const passengers = ref([])
const selectedPassengerIds = ref([])
const offer = computed(() => booking.state.activeOffer)
const hold = computed(() => booking.state.activeHold)
const selectedFlight = computed(() => booking.state.selectedFlight)
const createdOrder = ref(null)
const creatingHold = ref(false)
const creatingOrder = ref(false)
const requiredPassengerCount = computed(() => Number(offer.value?.request?.seated_travelers || 0))
const passengerCountMismatch = computed(() => requiredPassengerCount.value > 0 && selectedPassengerIds.value.length !== requiredPassengerCount.value)
const selectedPassengerNames = computed(() => passengers.value.filter((item) => selectedPassengerIds.value.includes(item.id)).map((item) => item.name))
const canCreateOrder = computed(() => Boolean(hold.value) && !creatingOrder.value && !passengerCountMismatch.value && selectedPassengerIds.value.length > 0)

const draft = reactive({
  ...booking.defaultSearchParams,
  ...booking.state.bookingDraft
})

watch(
  draft,
  (value) => booking.setBookingDraft(value),
  { deep: true }
)

watch(
  () => offer.value?.offer_id,
  () => syncPassengerSelection()
)

watch(passengers, () => syncPassengerSelection())

function syncPassengerSelection() {
  const validIds = new Set(passengers.value.map((item) => item.id))
  const keptIds = selectedPassengerIds.value.filter((id) => validIds.has(id))
  const required = requiredPassengerCount.value

  if (!required) {
    selectedPassengerIds.value = keptIds
    return
  }

  if (keptIds.length === required) {
    selectedPassengerIds.value = keptIds
    return
  }

  const autoSelected = passengers.value.slice(0, required).map((item) => item.id)
  selectedPassengerIds.value = autoSelected
}

async function loadPassengers() {
  try {
    passengers.value = await listPassengers()
    syncPassengerSelection()
  } catch (error) {
    notices.error('加载乘机人失败', error.message)
  }
}

async function refreshQuote() {
  if (!selectedFlight.value) return
  try {
    const payload = await createOfferQuote({
      flight_instance_id: selectedFlight.value.flight_instance_id,
      cabin_class: draft.cabin_class,
      adult_count: draft.adult_count,
      child_count: draft.child_count,
      infant_count: draft.infant_count,
      checked_baggage_pieces: draft.checked_baggage_pieces,
      include_seat_selection: draft.include_seat_selection
    })
    booking.setActiveOffer(payload)
    booking.setActiveHold(null)
    syncPassengerSelection()
    notices.success('报价已刷新')
  } catch (error) {
    notices.error('报价失败', error.message)
  }
}

async function createHoldFromOffer() {
  if (!offer.value) {
    notices.error('无法创建 Hold', '请先刷新并获取有效报价。')
    return
  }
  creatingHold.value = true
  try {
    const payload = await createHold(offer.value.offer_id)
    booking.setActiveHold(payload)
    notices.success('库存已锁定', `hold_id=${payload.hold_id}`)
  } catch (error) {
    notices.error('锁定库存失败', error.message)
  } finally {
    creatingHold.value = false
  }
}

async function createOrderFromHold() {
  if (!hold.value) {
    notices.error('无法创建订单', '请先完成库存锁定。')
    return
  }
  if (passengerCountMismatch.value) {
    notices.error('无法创建订单', `当前报价需要 ${requiredPassengerCount.value} 位有座旅客，请调整乘机人选择。`)
    return
  }
  creatingOrder.value = true
  try {
    const primaryPassenger = passengers.value.find((item) => item.id === selectedPassengerIds.value[0])
    const payload = await createOrder({
      hold_id: hold.value.hold_id,
      passenger_ids: selectedPassengerIds.value,
      contact_name: primaryPassenger?.name || auth.state.member?.mobile || '旅客联系人',
      contact_mobile: auth.state.member?.mobile || '',
      idempotency_key: makeIdempotencyKey('order')
    })
    createdOrder.value = payload.order
    notices.success('订单创建成功', payload.order.order_no)
  } catch (error) {
    notices.error('创建订单失败', error.message)
  } finally {
    creatingOrder.value = false
  }
}

async function hydrateExistingOffer() {
  if (!booking.state.activeOffer?.offer_id) return
  try {
    const payload = await getOffer(booking.state.activeOffer.offer_id)
    booking.setActiveOffer(payload)
  } catch {
    booking.setActiveOffer(null)
  }
}

async function hydrateExistingHold() {
  if (!booking.state.activeHold?.hold_id) return
  try {
    const payload = await getHold(booking.state.activeHold.hold_id)
    booking.setActiveHold(payload)
  } catch {
    booking.setActiveHold(null)
  }
}

onMounted(async () => {
  await loadPassengers()
  await hydrateExistingOffer()
  await hydrateExistingHold()
  if (selectedFlight.value && !offer.value) {
    await refreshQuote()
  } else {
    syncPassengerSelection()
  }
})
</script>
