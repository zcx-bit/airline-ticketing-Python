<template>
  <section class="page-section narrow-page">
    <div class="card-surface" v-if="orderSummary">
      <div class="section-header">
        <div>
          <p class="eyebrow">支付中心</p>
          <h1>{{ orderSummary.display.route }}</h1>
          <p>{{ orderSummary.display.flight_display }} · {{ orderSummary.order.order_no }}</p>
        </div>
      </div>

      <div class="payment-grid">
        <div class="metric-box">
          <span>订单状态</span>
          <strong>{{ orderSummary.order.status_display }}</strong>
        </div>
        <div class="metric-box">
          <span>应付金额</span>
          <strong>{{ formatCurrency(orderSummary.order.total_amount, orderSummary.order.currency) }}</strong>
        </div>
        <div class="metric-box">
          <span>支付单号</span>
          <strong class="mono">{{ paymentIntent?.payment_reference || orderSummary.order.payment?.payment_reference || '-' }}</strong>
        </div>
      </div>

      <div class="helper-card">
        <strong>当前为测试支付通道</strong>
        <p>在本地环境下，系统会创建支付单并模拟回调（webhook），用于验证“支付 → 出票”的异步链路。</p>
      </div>

      <div class="button-row">
        <button class="button button-secondary" @click="createIntent">创建支付单</button>
        <button class="button button-primary" :disabled="!paymentReference || paying" @click="simulateSuccess">
          {{ paying ? '支付处理中...' : '确认支付（模拟）' }}
        </button>
        <button class="button button-secondary" @click="refreshOrder">刷新订单</button>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { createPaymentIntent, getOrderSummary, postPaymentWebhook } from '../../api/orders'
import { useNoticeStore } from '../../stores/notice'
import { formatCurrency, makeIdempotencyKey } from '../../utils/formatters'
import { useRouteState } from '../../router'

const notices = useNoticeStore()
const routeState = useRouteState()
const orderNo = computed(() => routeState.params.orderNo)
const orderSummary = ref(null)
const paymentIntent = ref(null)
const paying = ref(false)

const paymentReference = computed(() => paymentIntent.value?.payment_reference || orderSummary.value?.order?.payment?.payment_reference)

async function refreshOrder() {
  try {
    orderSummary.value = await getOrderSummary(orderNo.value)
  } catch (error) {
    notices.error('加载订单失败', error.message)
  }
}

async function createIntent() {
  try {
    paymentIntent.value = await createPaymentIntent(orderNo.value)
    notices.success('支付单已创建', paymentIntent.value.payment_reference)
    await refreshOrder()
  } catch (error) {
    notices.error('创建支付单失败', error.message)
  }
}

async function simulateSuccess() {
  if (!paymentReference.value) return
  paying.value = true
  try {
    await postPaymentWebhook({
      payment_reference: paymentReference.value,
      status: 'SUCCEEDED',
      paid_amount: orderSummary.value.order.total_amount,
      provider_event_id: makeIdempotencyKey('webhook'),
      provider_transaction_id: makeIdempotencyKey('txn')
    })
    notices.success('支付成功回调已提交')
    await refreshOrder()
  } catch (error) {
    notices.error('模拟支付失败', error.message)
  } finally {
    paying.value = false
  }
}

onMounted(refreshOrder)
</script>
