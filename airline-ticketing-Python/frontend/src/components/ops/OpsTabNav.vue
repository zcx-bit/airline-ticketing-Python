<template>
  <div class="tab-strip">
    <button
      v-for="item in items"
      :key="item.key"
      class="tab-strip__item"
      :class="{ 'is-active': modelValue === item.key }"
      @click="$emit('update:modelValue', item.key)"
    >
      <strong>{{ item.label }}</strong>
      <small v-if="item.desc">{{ item.desc }}</small>
    </button>
  </div>
</template>

<script setup>
defineProps({
  modelValue: { type: String, default: '' },
  items: { type: Array, default: () => [] }
})

defineEmits(['update:modelValue'])
</script>
