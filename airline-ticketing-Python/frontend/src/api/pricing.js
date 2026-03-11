import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function listPricingModels() {
  const { data } = await api.get('/business/api/v1/pricing/models/')
  return unwrapEnvelope(data)
}

export async function getActivePricingModel() {
  const { data } = await api.get('/business/api/v1/pricing/models/active/')
  return unwrapEnvelope(data)
}

export async function trainPricingModel(payload = {}) {
  const { data } = await api.post('/business/api/v1/pricing/models/train/', payload)
  return unwrapEnvelope(data)
}

export async function activatePricingModel(version) {
  const { data } = await api.post(`/business/api/v1/pricing/models/${version}/activate/`)
  return unwrapEnvelope(data)
}

export async function previewPricing(payload) {
  const { data } = await api.post('/business/api/v1/pricing/preview/', payload)
  return unwrapEnvelope(data)
}
