import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function getJourneyOverview(orderNo) {
  const { data } = await api.get(`/business/api/v1/orders/${orderNo}/journey/`)
  return unwrapEnvelope(data)
}

export async function getSeatMap(orderNo) {
  const { data } = await api.get(`/business/api/v1/orders/${orderNo}/seat-map/`)
  return unwrapEnvelope(data)
}

export async function selectSeat(orderNo, payload) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/seat-select/`, payload)
  return unwrapEnvelope(data)
}

export async function releaseSeat(orderNo, payload) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/seat-release/`, payload)
  return unwrapEnvelope(data)
}

export async function quoteBaggage(orderNo, payload) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/baggage-quote/`, payload)
  return unwrapEnvelope(data)
}

export async function purchaseBaggage(orderNo, payload) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/baggage-purchase/`, payload)
  return unwrapEnvelope(data)
}

export async function getCheckinEligibility(orderNo, payload = {}) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/checkin-eligibility/`, payload)
  return unwrapEnvelope(data)
}

export async function submitCheckin(orderNo, payload = {}) {
  const { data } = await api.post(`/business/api/v1/orders/${orderNo}/checkin-submit/`, payload)
  return unwrapEnvelope(data)
}

export async function listBoardingPasses(orderNo) {
  const { data } = await api.get(`/business/api/v1/orders/${orderNo}/boarding-passes/`)
  return unwrapEnvelope(data)
}
