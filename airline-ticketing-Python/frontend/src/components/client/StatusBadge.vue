<template>
  <span class="status-badge" :class="badgeClass">{{ label || status }}</span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  status: String,
  label: String
})

const badgeClass = computed(() => {
  const value = props.status || ''
  if (['TICKETED', 'SUCCEEDED', 'CHECKED_IN', 'ACTIVE', 'COMPLETED'].includes(value)) return 'status-success'
  if (['PENDING_PAYMENT', 'TICKETING', 'INITIATED', 'PENDING_CONFIRMATION'].includes(value)) return 'status-warning'
  if (['REFUNDED', 'CANCELLED', 'FAILED', 'RELEASED', 'VOIDED'].includes(value)) return 'status-neutral'
  if (['TICKETING_FAILED', 'PAYMENT_FAILED', 'REJECTED'].includes(value)) return 'status-danger'
  return 'status-info'
})
</script>
