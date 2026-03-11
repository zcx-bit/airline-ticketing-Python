<template>
  <div class="blank-shell">
    <component :is="route.component" />
  </div>
</template>

<script setup>
defineProps({
  route: {
    type: Object,
    required: true
  }
})
</script>
