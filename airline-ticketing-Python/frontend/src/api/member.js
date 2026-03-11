import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function sendLoginCode(mobile) {
  const { data } = await api.post('/member/member/send-code', { mobile })
  return unwrapEnvelope(data)
}

export async function loginWithCode(mobile, code) {
  const { data } = await api.post('/member/member/login', { mobile, code })
  return unwrapEnvelope(data)
}


export async function listPassengers() {
  const { data } = await api.get('/member/passenger/query-mine')
  return unwrapEnvelope(data)
}

export async function savePassenger(payload) {
  const normalizedPayload = { ...payload }
  if (normalizedPayload.id == null || normalizedPayload.id === '') {
    delete normalizedPayload.id
  }
  const { data } = await api.post('/member/passenger/save', normalizedPayload)
  return unwrapEnvelope(data)
}

export async function deletePassenger(id) {
  const { data } = await api.delete(`/member/passenger/delete/${id}`)
  return unwrapEnvelope(data)
}


export async function getProfileSummary() {
  const { data } = await api.get('/member/profile/summary')
  return unwrapEnvelope(data)
}
