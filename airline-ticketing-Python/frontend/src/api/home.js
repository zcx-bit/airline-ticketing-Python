import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function getLanding() {
  const { data } = await api.get('/business/api/v1/home/landing/')
  return unwrapEnvelope(data)
}
