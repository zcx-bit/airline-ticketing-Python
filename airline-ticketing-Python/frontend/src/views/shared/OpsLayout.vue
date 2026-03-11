<template>
  <div class="ops-shell">
    <OpsHeader />
    <div class="ops-shell__body">
      <OpsSider />
      <main class="ops-content">
        <component :is="route.component" />
      </main>
    </div>
  </div>
</template>

<script setup>
import OpsHeader from '../../components/ops/OpsHeader.vue'
import OpsSider from '../../components/ops/OpsSider.vue'

defineProps({
  route: {
    type: Object,
    required: true
  }
})
</script>
