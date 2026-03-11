import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function createHold(offerId) {
  const { data } = await api.post('/business/api/v1/holds/', { offer_id: offerId })
  return unwrapEnvelope(data)
}

export async function getHold(holdId) {
  const { data } = await api.get(`/business/api/v1/holds/${holdId}/`)
  return unwrapEnvelope(data)
}

export async function releaseHold(holdId, reason = '') {
  const payload = reason ? { reason } : {}
  const { data } = await api.post(`/business/api/v1/holds/${holdId}/release/`, payload)
  return unwrapEnvelope(data)
}
