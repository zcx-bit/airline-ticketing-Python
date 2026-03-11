<template>
  <section class="page-section two-column-layout">
    <div class="card-surface">
      <div class="section-header">
        <div>
          <h1>托运行李</h1>
          <p>支持先报价，再购买；和订单/Journey 状态联动。</p>
        </div>
      </div>
      <form class="embedded-form" @submit.prevent="quote">
        <label>
          旅客
          <select v-model="orderPassengerId">
            <option value="">请选择旅客</option>
            <option v-for="item in passengerOptions" :key="item.id" :value="String(item.id)">{{ item.name }}</option>
          </select>
        </label>
        <label>
          件数
          <input v-model.number="pieces" type="number" min="1" max="8" />
        </label>
        <label>
          总重量（kg）
          <input v-model.number="totalWeightKg" type="number" min="0" step="0.5" />
        </label>
        <div class="button-row">
          <button class="button button-secondary" type="submit">报价</button>
          <button class="button button-primary" type="button" :disabled="!quotePayload" @click="purchase">购买</button>
        </div>
      </form>
    </div>

    <div class="stack-column">
      <div class="card-surface" v-if="quotePayload">
        <h3>托运报价</h3>
        <pre>{{ pretty(quotePayload) }}</pre>
      </div>
      <div class="card-surface" v-if="journeyOverview">
        <h3>已有购买</h3>
        <pre>{{ pretty(journeyOverview.baggage_purchases) }}</pre>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { getJourneyOverview, purchaseBaggage, quoteBaggage } from '../../api/journey'
import { getOrder } from '../../api/orders'
import { useNoticeStore } from '../../stores/notice'
import { useRouteState } from '../../router'

const routeState = useRouteState()
const notices = useNoticeStore()
const orderDetail = ref(null)
const passengerOptions = ref([])
const orderPassengerId = ref('')
const pieces = ref(1)
const totalWeightKg = ref(23)
const quotePayload = ref(null)
const journeyOverview = ref(null)
const pretty = (value) => JSON.stringify(value, null, 2)

async function loadBase() {
  orderDetail.value = await getOrder(routeState.params.orderNo)
  passengerOptions.value = orderDetail.value.passengers || []
  if (!orderPassengerId.value && passengerOptions.value.length) {
    orderPassengerId.value = String(passengerOptions.value[0].id)
  }
  journeyOverview.value = await getJourneyOverview(routeState.params.orderNo)
}

async function quote() {
  try {
    quotePayload.value = await quoteBaggage(routeState.params.orderNo, {
      order_passenger_id: Number(orderPassengerId.value),
      pieces: pieces.value,
      total_weight_kg: totalWeightKg.value
    })
    notices.success('托运报价已生成')
  } catch (error) {
    notices.error('托运报价失败', error.message)
  }
}

async function purchase() {
  try {
    await purchaseBaggage(routeState.params.orderNo, {
      order_passenger_id: Number(orderPassengerId.value),
      pieces: pieces.value,
      total_weight_kg: totalWeightKg.value,
      note: 'client purchase'
    })
    notices.success('托运购买成功')
    await loadBase()
  } catch (error) {
    notices.error('托运购买失败', error.message)
  }
}

onMounted(async () => {
  try {
    await loadBase()
  } catch (error) {
    notices.error('页面初始化失败', error.message)
  }
})
</script>
