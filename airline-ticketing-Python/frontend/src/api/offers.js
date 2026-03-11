import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function createOfferQuote(payload) {
  const { data } = await api.post('/business/api/v1/offers/quote/', payload)
  return unwrapEnvelope(data)
}

export async function getOffer(offerId) {
  const { data } = await api.get(`/business/api/v1/offers/${offerId}/`)
  return unwrapEnvelope(data)
}
