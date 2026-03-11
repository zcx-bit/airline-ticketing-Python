import { markRaw, reactive } from 'vue'
import HomeView from './views/client/HomeView.vue'
import SearchView from './views/client/SearchView.vue'
import LoginView from './views/client/LoginView.vue'
import PassengerView from './views/client/PassengerView.vue'
import BookingConfirmView from './views/client/BookingConfirmView.vue'
import PaymentView from './views/client/PaymentView.vue'
import OrdersView from './views/client/OrdersView.vue'
import OrderDetailView from './views/client/OrderDetailView.vue'
import RefundView from './views/client/RefundView.vue'
import ChangeView from './views/client/ChangeView.vue'
import JourneyOverviewView from './views/client/JourneyOverviewView.vue'
import SeatView from './views/client/SeatView.vue'
import BaggageView from './views/client/BaggageView.vue'
import CheckinView from './views/client/CheckinView.vue'
import BoardingPassView from './views/client/BoardingPassView.vue'
import AssistantView from './views/client/AssistantView.vue'
import NotFoundView from './views/client/NotFoundView.vue'
import OpsLoginView from './views/ops/OpsLoginView.vue'
import OpsDashboardView from './views/ops/OpsDashboardView.vue'
import OpsBaseOverviewView from './views/ops/OpsBaseOverviewView.vue'
import OpsCommerceView from './views/ops/OpsCommerceView.vue'
import OpsServiceView from './views/ops/OpsServiceView.vue'
import OpsJourneyView from './views/ops/OpsJourneyView.vue'
import OpsPricingView from './views/ops/OpsPricingView.vue'
import OpsAgentView from './views/ops/OpsAgentView.vue'
import OpsObservabilityView from './views/ops/OpsObservabilityView.vue'
import OpsDevLabView from './views/ops/OpsDevLabView.vue'
import OpsNotFoundView from './views/ops/OpsNotFoundView.vue'
import { useAuthStore } from './stores/auth'
import { useOpsAuthStore } from './stores/opsAuth'

const routes = [
  { path: '/', component: HomeView, meta: { title: '首页', layout: 'client' } },
  { path: '/search', component: SearchView, meta: { title: '航班搜索', layout: 'client' } },
  { path: '/login', component: LoginView, meta: { title: '登录', layout: 'blank', guestOnly: true } },
  { path: '/profile/passengers', component: PassengerView, meta: { title: '乘机人管理', layout: 'client', requiresAuth: true } },
  { path: '/booking/confirm', component: BookingConfirmView, meta: { title: '确认预订', layout: 'client', requiresAuth: true } },
  { path: '/booking/pay/:orderNo', component: PaymentView, meta: { title: '支付', layout: 'client', requiresAuth: true } },
  { path: '/orders', component: OrdersView, meta: { title: '我的订单', layout: 'client', requiresAuth: true } },
  { path: '/orders/:orderNo', component: OrderDetailView, meta: { title: '订单详情', layout: 'client', requiresAuth: true } },
  { path: '/orders/:orderNo/refund', component: RefundView, meta: { title: '退票', layout: 'client', requiresAuth: true } },
  { path: '/orders/:orderNo/change', component: ChangeView, meta: { title: '改签', layout: 'client', requiresAuth: true } },
  { path: '/journey/:orderNo', component: JourneyOverviewView, meta: { title: '出行服务', layout: 'client', requiresAuth: true } },
  { path: '/journey/:orderNo/seat', component: SeatView, meta: { title: '值机选座', layout: 'client', requiresAuth: true } },
  { path: '/journey/:orderNo/baggage', component: BaggageView, meta: { title: '托运行李', layout: 'client', requiresAuth: true } },
  { path: '/journey/:orderNo/checkin', component: CheckinView, meta: { title: '在线值机', layout: 'client', requiresAuth: true } },
  { path: '/journey/:orderNo/boarding-pass', component: BoardingPassView, meta: { title: '登机牌', layout: 'client', requiresAuth: true } },
  { path: '/assistant', component: AssistantView, meta: { title: '智能助手', layout: 'client' } },
  { path: '/ops', component: OpsDashboardView, meta: { title: '运营总览', layout: 'ops', requiresAdmin: true } },
  { path: '/ops/login', component: OpsLoginView, meta: { title: '后台登录', layout: 'blank', opsGuestOnly: true } },
  { path: '/ops/dashboard', component: OpsDashboardView, meta: { title: '运营总览', layout: 'ops', requiresAdmin: true } },
  { path: '/ops/base/overview', component: OpsBaseOverviewView, meta: { title: '基础数据', layout: 'ops', requiresAdmin: true } },
  { path: '/ops/commerce/orders', component: OpsCommerceView, meta: { title: '交易与库存', layout: 'ops', requiresAdmin: true } },
  { path: '/ops/service/fare-rules', component: OpsServiceView, meta: { title: '服务保障', layout: 'ops', requiresAdmin: true } },
  { path: '/ops/journey/overview', component: OpsJourneyView, meta: { title: 'Journey 运营', layout: 'ops', requiresAdmin: true } },
  { path: '/ops/pricing/models', component: OpsPricingView, meta: { title: '定价中台', layout: 'ops', requiresAdmin: true } },
  { path: '/ops/agent/overview', component: OpsAgentView, meta: { title: 'Agent 运营', layout: 'ops', requiresAdmin: true } },
  { path: '/ops/observability/overview', component: OpsObservabilityView, meta: { title: '监控运维', layout: 'ops', requiresAdmin: true } },
  { path: '/ops/system/dev-lab', component: OpsDevLabView, meta: { title: '系统诊断', layout: 'ops', requiresAdmin: true } }
]

function normalizePath(path) {
  if (!path) return '/'
  return path.length > 1 && path.endsWith('/') ? path.slice(0, -1) : path
}

function parseQuery(search) {
  const params = new URLSearchParams(search || '')
  const result = {}
  params.forEach((value, key) => {
    result[key] = value
  })
  return result
}

function buildUrl(path, query = {}) {
  const url = new URL(window.location.origin + normalizePath(path))
  Object.entries(query || {}).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    url.searchParams.set(key, String(value))
  })
  return url.pathname + url.search
}

function matchRoute(pathname) {
  const target = normalizePath(pathname)
  for (const route of routes) {
    const pattern = normalizePath(route.path)
    const routeParts = pattern.split('/').filter(Boolean)
    const targetParts = target.split('/').filter(Boolean)
    if (routeParts.length !== targetParts.length) continue

    const params = {}
    let matched = true
    for (let index = 0; index < routeParts.length; index += 1) {
      const routePart = routeParts[index]
      const targetPart = targetParts[index]
      if (routePart.startsWith(':')) {
        params[routePart.slice(1)] = decodeURIComponent(targetPart)
        continue
      }
      if (routePart !== targetPart) {
        matched = false
        break
      }
    }
    if (matched) {
      return { ...route, params }
    }
  }
  if (target.startsWith('/ops')) {
    return { path: target, component: OpsNotFoundView, meta: { title: '后台页面不存在', layout: 'ops', requiresAdmin: true }, params: {} }
  }
  return { path: target, component: NotFoundView, meta: { title: '页面不存在', layout: 'client' }, params: {} }
}

const routeState = reactive({
  path: '/',
  fullPath: '/',
  query: {},
  params: {},
  meta: { layout: 'client' },
  component: markRaw(HomeView)
})

function applyRoute(urlLike) {
  const url = new URL(urlLike, window.location.origin)
  const match = matchRoute(url.pathname)
  routeState.path = normalizePath(url.pathname)
  routeState.fullPath = routeState.path + url.search
  routeState.query = parseQuery(url.search)
  routeState.params = match.params || {}
  routeState.meta = match.meta || { layout: 'client' }
  routeState.component = markRaw(match.component)
  document.title = routeState.meta?.layout === 'ops'
    ? `${routeState.meta.title || '运营后台'} · Airline Ops Console`
    : `${routeState.meta.title || 'Airline Ticketing'} · Airline Ticketing`
}

function guardNavigation(urlLike) {
  const auth = useAuthStore()
  const opsAuth = useOpsAuthStore()
  const url = new URL(urlLike, window.location.origin)
  const match = matchRoute(url.pathname)

  if (match.meta?.requiresAdmin && !opsAuth.isAuthenticated.value) {
    return buildUrl('/ops/login', { redirect: url.pathname + url.search })
  }
  if (match.meta?.opsGuestOnly && opsAuth.isAuthenticated.value) {
    return buildUrl('/ops/dashboard')
  }
  if (match.meta?.requiresAuth && !auth.isAuthenticated.value) {
    return buildUrl('/login', { redirect: url.pathname + url.search })
  }
  if (match.meta?.guestOnly && auth.isAuthenticated.value) {
    return buildUrl('/')
  }
  return url.pathname + url.search
}

export function navigate(path, options = {}) {
  const nextUrl = buildUrl(path, options.query)
  const guarded = guardNavigation(nextUrl)
  if (options.replace) {
    window.history.replaceState({}, '', guarded)
  } else {
    window.history.pushState({}, '', guarded)
  }
  applyRoute(window.location.href)
}

export function useRouteState() {
  return routeState
}

export function useRouter() {
  return { navigate }
}

export function startRouter() {
  window.addEventListener('popstate', () => applyRoute(window.location.href))
  const guarded = guardNavigation(window.location.href)
  const current = window.location.pathname + window.location.search
  if (guarded !== current) {
    window.history.replaceState({}, '', guarded)
  }
  applyRoute(window.location.href)
}
