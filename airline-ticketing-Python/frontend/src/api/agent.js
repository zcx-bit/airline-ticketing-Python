import { api } from './client'
import { unwrapEnvelope } from './envelope'

export async function listAgentTools() {
  const { data } = await api.get('/business/api/v1/agent/tools/')
  return unwrapEnvelope(data)
}

export async function listAgentSessions() {
  const { data } = await api.get('/business/api/v1/agent/sessions/')
  return unwrapEnvelope(data)
}

export async function createAgentSession(payload = {}) {
  const { data } = await api.post('/business/api/v1/agent/sessions/', payload)
  return unwrapEnvelope(data)
}

export async function getAgentSession(sessionId) {
  const { data } = await api.get(`/business/api/v1/agent/sessions/${sessionId}/`)
  return unwrapEnvelope(data)
}

export async function runAgent(sessionId, payload = {}) {
  const { data } = await api.post(`/business/api/v1/agent/sessions/${sessionId}/runs/`, payload)
  return unwrapEnvelope(data)
}

export async function confirmAgentRun(sessionId, runId, confirmed = true) {
  const { data } = await api.post(`/business/api/v1/agent/sessions/${sessionId}/runs/${runId}/confirm/`, {
    confirmed
  })
  return unwrapEnvelope(data)
}
