<template>
  <div>
    <ToastStack />
    <component :is="layoutComponent" :route="routeState" />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import ToastStack from './components/common/ToastStack.vue'
import ClientLayout from './views/shared/ClientLayout.vue'
import BlankLayout from './views/shared/BlankLayout.vue'
import OpsLayout from './views/shared/OpsLayout.vue'
import { useRouteState } from './router'

const routeState = useRouteState()

const layoutComponent = computed(() => {
  if (routeState.meta?.layout === 'blank') return BlankLayout
  if (routeState.meta?.layout === 'ops') return OpsLayout
  return ClientLayout
})
</script>
