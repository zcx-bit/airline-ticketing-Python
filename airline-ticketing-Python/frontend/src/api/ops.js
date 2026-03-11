import axios from 'axios'
import { unwrapEnvelope } from './envelope'
import { extractApiErrorMessage } from './errorMessage'

const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
const OPS_TOKEN_KEY = 'ops_token'

export const opsApi = axios.create({
  baseURL,
  timeout: 15000
})

opsApi.interceptors.request.use((config) => {
  const token = localStorage.getItem(OPS_TOKEN_KEY)
  if (token) {
    config.headers = config.headers || {}
    config.headers['x-ops-token'] = token
  }
  return config
})

opsApi.interceptors.response.use(
  (response) => response,
  (error) => {
    const data = error?.response?.data
    if (data !== undefined) {
      return Promise.reject(new Error(extractApiErrorMessage(data, '请求失败')))
    }
    return Promise.reject(error)
  }
)

async function get(url, params) {
  const { data } = await opsApi.get(url, { params })
  return unwrapEnvelope(data)
}

async function post(url, payload) {
  const { data } = await opsApi.post(url, payload)
  return unwrapEnvelope(data)
}

async function put(url, payload) {
  const { data } = await opsApi.put(url, payload)
  return unwrapEnvelope(data)
}

async function del(url) {
  const { data } = await opsApi.delete(url)
  return unwrapEnvelope(data)
}

export async function opsLogin(payload) {
  return post('/ops/api/v1/auth/login/', payload)
}

export async function getOpsMe() {
  return get('/ops/api/v1/auth/me/')
}

export async function getOpsDashboard() {
  return get('/ops/api/v1/dashboard/summary/')
}

export async function getOpsBaseOverview() {
  return get('/ops/api/v1/base/overview/')
}

export async function listOpsAirports(params = {}) {
  return get('/ops/api/v1/base/airports/', params)
}

export async function createOpsAirport(payload) {
  return post('/ops/api/v1/base/airports/', payload)
}

export async function updateOpsAirport(id, payload) {
  return put(`/ops/api/v1/base/airports/${id}/`, payload)
}

export async function deleteOpsAirport(id) {
  return del(`/ops/api/v1/base/airports/${id}/`)
}

export async function listOpsRoutes(params = {}) {
  return get('/ops/api/v1/base/routes/', params)
}

export async function createOpsRoute(payload) {
  return post('/ops/api/v1/base/routes/', payload)
}

export async function updateOpsRoute(id, payload) {
  return put(`/ops/api/v1/base/routes/${id}/`, payload)
}

export async function deleteOpsRoute(id) {
  return del(`/ops/api/v1/base/routes/${id}/`)
}

export async function listOpsAircraft(params = {}) {
  return get('/ops/api/v1/base/aircraft/', params)
}

export async function createOpsAircraft(payload) {
  return post('/ops/api/v1/base/aircraft/', payload)
}

export async function updateOpsAircraft(id, payload) {
  return put(`/ops/api/v1/base/aircraft/${id}/`, payload)
}

export async function deleteOpsAircraft(id) {
  return del(`/ops/api/v1/base/aircraft/${id}/`)
}

export async function listOpsFlights(params = {}) {
  return get('/ops/api/v1/base/flights/', params)
}

export async function createOpsFlight(payload) {
  return post('/ops/api/v1/base/flights/', payload)
}

export async function updateOpsFlight(id, payload) {
  return put(`/ops/api/v1/base/flights/${id}/`, payload)
}

export async function deleteOpsFlight(id) {
  return del(`/ops/api/v1/base/flights/${id}/`)
}

export async function listOpsFlightInstances(params = {}) {
  return get('/ops/api/v1/base/flight-instances/', params)
}

export async function createOpsFlightInstance(payload) {
  return post('/ops/api/v1/base/flight-instances/', payload)
}

export async function updateOpsFlightInstance(id, payload) {
  return put(`/ops/api/v1/base/flight-instances/${id}/`, payload)
}

export async function deleteOpsFlightInstance(id) {
  return del(`/ops/api/v1/base/flight-instances/${id}/`)
}

export async function getOpsCommerceOverview(params = {}) {
  return get('/ops/api/v1/commerce/overview/', params)
}

export async function listOpsOrders(params = {}) {
  return get('/ops/api/v1/commerce/orders/', params)
}

export async function getOpsOrderDetail(orderNo) {
  return get(`/ops/api/v1/commerce/orders/${orderNo}/`)
}

export async function listOpsPayments(params = {}) {
  return get('/ops/api/v1/commerce/payments/', params)
}

export async function getOpsServiceOverview() {
  return get('/ops/api/v1/service/overview/')
}

export async function getOpsServiceMeta() {
  return get('/ops/api/v1/service/meta/')
}

export async function listOpsFareRules(params = {}) {
  return get('/ops/api/v1/service/fare-rules/', params)
}

export async function createOpsFareRule(payload) {
  return post('/ops/api/v1/service/fare-rules/', payload)
}

export async function updateOpsFareRule(id, payload) {
  return put(`/ops/api/v1/service/fare-rules/${id}/`, payload)
}

export async function deleteOpsFareRule(id) {
  return del(`/ops/api/v1/service/fare-rules/${id}/`)
}

export async function listOpsServiceRecords(params = {}) {
  return get('/ops/api/v1/service/records/', params)
}

export async function getOpsServiceRecord(serviceNo) {
  return get(`/ops/api/v1/service/records/${serviceNo}/`)
}

export async function getOpsJourneyOverview() {
  return get('/ops/api/v1/journey/overview/')
}

export async function listOpsSeatAssignments(params = {}) {
  return get('/ops/api/v1/journey/seat-assignments/', params)
}

export async function listOpsCheckins(params = {}) {
  return get('/ops/api/v1/journey/checkins/', params)
}

export async function listOpsBaggagePurchases(params = {}) {
  return get('/ops/api/v1/journey/baggage-purchases/', params)
}

export async function getOpsPricingOverview() {
  return get('/ops/api/v1/pricing/overview/')
}

export async function activateOpsPricingModel(version) {
  return post(`/ops/api/v1/pricing/models/${version}/activate/`)
}

export async function trainOpsPricingModel(payload) {
  return post('/ops/api/v1/pricing/train/', payload)
}

export async function previewOpsPricing(payload) {
  return post('/ops/api/v1/pricing/preview/', payload)
}

export async function getOpsAgentOverview() {
  return get('/ops/api/v1/agent/overview/')
}

export async function getOpsObservabilityOverview() {
  return get('/ops/api/v1/observability/overview/')
}

export async function getOpsDevLab() {
  return get('/ops/api/v1/system/dev-lab/')
}

// Agent sessions / runs
export async function listOpsAgentSessions(params = {}) {
  // 后端 ViewSet 支持 keyword/status（也兼容 q）
  return get('/ops/api/v1/agent/sessions/', params)
}

export async function getOpsAgentSession(sessionId) {
  return get(`/ops/api/v1/agent/sessions/${encodeURIComponent(sessionId)}/`)
}

export async function listOpsAgentRuns(params = {}) {
  // 后端 ViewSet 支持 keyword/status/planner_mode/selected_tool（也兼容 q）
  return get('/ops/api/v1/agent/runs/', params)
}

export async function getOpsAgentRun(runId) {
  return get(`/ops/api/v1/agent/runs/${encodeURIComponent(runId)}/`)
}