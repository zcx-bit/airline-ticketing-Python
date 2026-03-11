<template>
  <div v-if="modelValue" class="drawer-overlay" @click.self="$emit('update:modelValue', false)">
    <aside class="drawer-panel">
      <div class="drawer-header">
        <div>
          <p v-if="eyebrow" class="eyebrow">{{ eyebrow }}</p>
          <h2>{{ title }}</h2>
          <p v-if="description" class="subtle">{{ description }}</p>
        </div>
        <button class="button button-secondary button-small" @click="$emit('update:modelValue', false)">关闭</button>
      </div>
      <div class="drawer-body">
        <slot />
      </div>
    </aside>
  </div>
</template>

<script setup>
defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  description: { type: String, default: '' },
  eyebrow: { type: String, default: '' }
})

defineEmits(['update:modelValue'])
</script>
