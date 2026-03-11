<template>
  <aside class="ops-sider">
    <div class="ops-menu-group" v-for="group in groups" :key="group.title">
      <p class="ops-menu-group__title">{{ group.title }}</p>
      <button
        v-for="item in group.items"
        :key="item.path"
        class="ops-menu-item"
        :class="{ 'is-active': isActive(item.path) }"
        @click="go(item.path)"
      >
        <strong>{{ item.label }}</strong>
        <small>{{ item.desc }}</small>
      </button>
    </div>
  </aside>
</template>

<script setup>
import { navigate, useRouteState } from '../../router'

const route = useRouteState()

const groups = [
  {
    title: '总览',
    items: [
      { path: '/ops/dashboard', label: '运营总览', desc: '核心卡片与最近动态' }
    ]
  },
  {
    title: '基础/交易',
    items: [
      { path: '/ops/base/overview', label: '基础数据', desc: '机场 / 航线 / 航班实例' },
      { path: '/ops/commerce/orders', label: '交易与库存', desc: '订单 / 支付 / 票务状态' }
    ]
  },
  {
    title: '服务 / Journey',
    items: [
      { path: '/ops/service/fare-rules', label: '服务保障', desc: '票规与退改签服务单' },
      { path: '/ops/journey/overview', label: 'Journey 运营', desc: '值机 / 选座 / 托运' }
    ]
  },
  {
    title: '模型 / Agent / 运维',
    items: [
      { path: '/ops/pricing/models', label: '定价中台', desc: '模型列表 / 激活 / 预览' },
      { path: '/ops/agent/overview', label: 'Agent 运营', desc: '会话 / run / 工具目录' },
      { path: '/ops/observability/overview', label: '监控运维', desc: '指标入口与快照' },
      { path: '/ops/system/dev-lab', label: '系统诊断', desc: '接口探针与系统入口' }
    ]
  }
]

function go(path) {
  navigate(path)
}

function isActive(path) {
  if (path === '/ops/dashboard') return route.path === '/ops' || route.path === '/ops/dashboard'
  return route.path.startsWith(path)
}
</script>
