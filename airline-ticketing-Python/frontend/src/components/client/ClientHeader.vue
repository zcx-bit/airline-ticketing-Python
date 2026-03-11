<template>
  <header class="client-header">
    <div class="client-header__inner">
      <a href="/" class="brand-block" @click.prevent="go('/')">
        <div class="brand-mark">AT</div>
        <div>
          <strong>Airline Ticketing</strong>
          <p>机票交易与出行服务平台</p>
        </div>
      </a>

      <nav class="top-nav">
        <a v-for="item in navItems" :key="item.path" :href="item.path" :class="['top-nav__item', isActive(item.path) && 'is-active']" @click.prevent="go(item.path)">
          {{ item.label }}
        </a>
      </nav>

      <div class="top-actions">
        <template v-if="auth.isAuthenticated.value">
          <div class="member-pill">
            <span class="member-pill__label">已登录</span>
            <strong>{{ auth.state.member?.mobile }}</strong>
          </div>
          <button class="button button-secondary button-small" @click="handleLogout">退出</button>
        </template>
        <template v-else>
          <button class="button button-secondary button-small" @click="go('/login')">登录 / 注册</button>
        </template>
      </div>
    </div>
  </header>
</template>

<script setup>
import { useAuthStore } from '../../stores/auth'
import { useNoticeStore } from '../../stores/notice'
import { navigate, useRouteState } from '../../router'

const auth = useAuthStore()
const routeState = useRouteState()
const notices = useNoticeStore()

const navItems = [
  { path: '/', label: '首页' },
  { path: '/search', label: '机票预订' },
  { path: '/orders', label: '我的订单' },
  { path: '/assistant', label: '智能助手' },
  { path: '/profile/passengers', label: '乘机人' },
  { path: '/ops/login', label: '运营后台' }
]

function go(path) {
  navigate(path)
}

function isActive(path) {
  if (path === '/') return routeState.path === '/'
  return routeState.path.startsWith(path)
}

function handleLogout() {
  auth.logout()
  notices.success('已退出登录')
  navigate('/')
}
</script>
