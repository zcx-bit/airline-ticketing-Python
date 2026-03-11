<template>
  <div class="app-shell">
    <ClientHeader />
    <main class="app-main">
      <component :is="route.component" />
    </main>
    <ClientFooter />
  </div>
</template>

<script setup>
import ClientHeader from '../../components/client/ClientHeader.vue'
import ClientFooter from '../../components/client/ClientFooter.vue'

defineProps({
  route: {
    type: Object,
    required: true
  }
})
</script>
