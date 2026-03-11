<template>
  <section class="page-section narrow-page">
    <div class="card-surface">
      <EmptyState title="页面不存在" description="可能是链接已变更，或者这部分客户端页面还没在本轮改造里完成。" button-text="返回首页" @action="() => navigate('/')" />
    </div>
  </section>
</template>

<script setup>
import EmptyState from '../../components/client/EmptyState.vue'
import { navigate } from '../../router'
</script>
