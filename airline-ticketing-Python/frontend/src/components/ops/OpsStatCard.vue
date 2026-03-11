<template>
  <article class="ops-stat-card">
    <div>
      <p>{{ title }}</p>
      <strong>{{ value }}</strong>
      <small v-if="subtitle">{{ subtitle }}</small>
    </div>
    <button v-if="href" class="button-link" @click="navigate(href)">查看</button>
  </article>
</template>

<script setup>
import { navigate } from '../../router'

defineProps({
  title: { type: String, required: true },
  value: { type: [String, Number], default: '—' },
  subtitle: { type: String, default: '' },
  href: { type: String, default: '' }
})
</script>
