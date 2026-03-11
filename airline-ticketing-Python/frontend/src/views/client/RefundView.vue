<template>
  <section class="page-section narrow-page">
    <div class="card-surface">
      <div class="section-header">
        <div>
          <h1>退票</h1>
          <p>页面进入后先获取 refund quote，再决定是否提交。</p>
        </div>
      </div>

      <div v-if="summary" class="helper-card">
        <strong>{{ summary.display.flight_display }}</strong>
        <p>{{ summary.display.route }} · {{ summary.order.order_no }}</p>
      </div>

      <div class="button-row">
        <button class="button button-secondary" @click="loadQuote">刷新退票报价</button>
        <button class="button button-primary" :disabled="!quotePayload" @click="submit">确认退票</button>
      </div>

      <div v-if="quotePayload" class="card-surface nested-card">
        <h3>退票报价</h3>
        <pre>{{ pretty(quotePayload) }}</pre>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { getOrderSummary } from '../../api/orders'
import { quoteRefund, submitRefund } from '../../api/servicing'
import { useNoticeStore } from '../../stores/notice'
import { makeIdempotencyKey } from '../../utils/formatters'
import { navigate, useRouteState } from '../../router'

const notices = useNoticeStore()
const routeState = useRouteState()
const summary = ref(null)
const quotePayload = ref(null)

const pretty = (value) => JSON.stringify(value, null, 2)

async function loadSummary() {
  summary.value = await getOrderSummary(routeState.params.orderNo)
}

async function loadQuote() {
  try {
    quotePayload.value = await quoteRefund(routeState.params.orderNo)
  } catch (error) {
    notices.error('退票报价失败', error.message)
  }
}

async function submit() {
  try {
    const payload = await submitRefund(routeState.params.orderNo, { idempotency_key: makeIdempotencyKey('refund') })
    notices.success('退票已提交', payload.service_record?.service_no || '')
    navigate(`/orders/${routeState.params.orderNo}`)
  } catch (error) {
    notices.error('退票失败', error.message)
  }
}

onMounted(async () => {
  try {
    await loadSummary()
    await loadQuote()
  } catch (error) {
    notices.error('页面初始化失败', error.message)
  }
})
</script>
