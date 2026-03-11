import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function listAirports() {
  const { data } = await api.get('/business/api/v1/airports/')
  return unwrapEnvelope(data)
}

export async function createAirport(payload) {
  const { data } = await api.post('/business/api/v1/airports/', payload)
  return unwrapEnvelope(data)
}

export async function deleteAirport(id) {
  const { data } = await api.delete(`/business/api/v1/airports/${id}/`)
  return unwrapEnvelope(data)
}
