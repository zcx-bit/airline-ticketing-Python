import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function listServiceRecords(orderNo) {
  const { data } = await api.get(`/business/api/v1/orders/${orderNo}/services/`)
  return unwrapEnvelope(data)
}

export async function quoteRefund(orderNo, payload = {}) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/refund-quote/`, payload)
  return unwrapEnvelope(data)
}

export async function submitRefund(orderNo, payload = {}) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/refund-submit/`, payload)
  return unwrapEnvelope(data)
}

export async function quoteChange(orderNo, newOfferId) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/change-quote/`, {
    new_offer_id: newOfferId
  })
  return unwrapEnvelope(data)
}

export async function submitChange(orderNo, payload = {}) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/change-submit/`, payload)
  return unwrapEnvelope(data)
}
