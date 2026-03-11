<template>
  <div class="empty-state">
    <strong>{{ title }}</strong>
    <p>{{ description }}</p>
    <button v-if="buttonText" class="button button-secondary" @click="$emit('action')">{{ buttonText }}</button>
  </div>
</template>

<script setup>
defineProps({
  title: String,
  description: String,
  buttonText: String
})

defineEmits(['action'])
</script>
