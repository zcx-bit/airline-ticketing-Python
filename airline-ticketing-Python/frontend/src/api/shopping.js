import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function searchFlights(params) {
  const { data } = await api.get('/business/api/v1/search/flights/', { params })
  return unwrapEnvelope(data)
}
