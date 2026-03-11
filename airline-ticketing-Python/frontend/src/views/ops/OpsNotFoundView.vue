<template>
  <section class="page-section narrow-page">
    <div class="card-surface">
      <p class="eyebrow">Ops Console</p>
      <h1>后台页面不存在</h1>
      <p class="subtle">当前路径没有映射到已完成的运营页。可以先回到总览，或者前往系统诊断页查看接口与运行入口。</p>
      <div class="button-row">
        <button class="button button-primary" @click="navigate('/ops/dashboard')">回运营总览</button>
        <button class="button button-secondary" @click="navigate('/ops/system/dev-lab')">去系统诊断</button>
      </div>
    </div>
  </section>
</template>

<script setup>
import { navigate } from '../../router'
</script>
