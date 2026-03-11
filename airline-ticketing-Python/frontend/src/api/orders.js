import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function listOrders() {
  const { data } = await api.get('/business/api/v1/orders/')
  return unwrapEnvelope(data)
}

export async function createOrder(payload) {
  const { data } = await api.post('/business/api/v1/orders/', payload)
  return unwrapEnvelope(data)
}

export async function getOrder(orderNo) {
  const { data } = await api.get(`/business/api/v1/orders/${orderNo}/`)
  return unwrapEnvelope(data)
}

export async function createPaymentIntent(orderNo, provider = 'MOCK_PAY') {
  const { data } = await api.post('/business/api/v1/payments/intents/', {
    order_no: orderNo,
    provider
  })
  return unwrapEnvelope(data)
}

export async function postPaymentWebhook(payload) {
  const { data } = await api.post('/business/api/v1/payments/webhook/', payload)
  return unwrapEnvelope(data)
}


export async function getOrderSummary(orderNo) {
  const { data } = await api.get(`/business/api/v1/orders/${orderNo}/summary/`)
  return unwrapEnvelope(data)
}
