<template>
  <div class="toast-stack">
    <transition-group name="toast-fade">
      <div v-for="notice in notices" :key="notice.id" class="toast-card" :class="`toast-${notice.type}`">
        <div class="toast-title-row">
          <strong>{{ notice.title }}</strong>
          <button class="toast-close" @click="remove(notice.id)">×</button>
        </div>
        <p v-if="notice.description">{{ notice.description }}</p>
      </div>
    </transition-group>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useNoticeStore } from '../../stores/notice'

const noticeStore = useNoticeStore()
const notices = computed(() => noticeStore.state.notices)
const remove = noticeStore.remove
</script>
