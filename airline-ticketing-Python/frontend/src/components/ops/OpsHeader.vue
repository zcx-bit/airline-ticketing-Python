<template>
  <header class="ops-header">
    <div class="ops-header__brand">
      <button class="ops-brand" @click="go('/ops/dashboard')">
        <span class="ops-brand__mark">AT</span>
        <span>
          <strong>Airline Ops Console</strong>
          <small>订单 · 服务 · Journey · 定价 · Agent</small>
        </span>
      </button>
      <div class="ops-breadcrumb">{{ breadcrumb }}</div>
    </div>

    <div class="ops-header__actions">
      <a class="ops-header__link" href="/" @click.prevent="go('/')">返回前台</a>
      <a class="ops-header__link" href="/admin/" target="_blank" rel="noreferrer">Django Admin</a>
      <div class="ops-user-pill">
        <span>{{ opsAuth.state.user?.display_name || opsAuth.state.user?.username }}</span>
        <small>{{ opsAuth.state.user?.role_display || opsAuth.state.user?.role }}</small>
      </div>
      <button class="button button-secondary button-small" @click="handleLogout">退出</button>
    </div>
  </header>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import { navigate, useRouteState } from '../../router'
import { getOpsMe } from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'
import { useOpsAuthStore } from '../../stores/opsAuth'

const opsAuth = useOpsAuthStore()
const notices = useNoticeStore()
const route = useRouteState()

const titleMap = {
  '/ops/dashboard': '运营总览',
  '/ops/base/overview': '基础数据',
  '/ops/commerce/orders': '交易与库存',
  '/ops/service/fare-rules': '服务保障',
  '/ops/journey/overview': 'Journey 运营',
  '/ops/pricing/models': '定价中台',
  '/ops/agent/overview': 'Agent 运营',
  '/ops/observability/overview': '监控运维',
  '/ops/system/dev-lab': '系统诊断'
}

const breadcrumb = computed(() => titleMap[route.path] || '后台运营')

function go(path) {
  navigate(path)
}

function handleLogout() {
  opsAuth.logout()
  notices.success('已退出后台登录')
  navigate('/ops/login')
}

onMounted(async () => {
  if (!opsAuth.isAuthenticated.value) return
  try {
    const payload = await getOpsMe()
    opsAuth.setUser(payload.user)
  } catch (error) {
    opsAuth.logout()
  }
})
</script>
