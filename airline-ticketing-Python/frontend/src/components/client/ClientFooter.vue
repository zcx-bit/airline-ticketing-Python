<template>
  <footer class="client-footer">
    <div class="client-footer__inner">
      <div>
        <strong>Airline Ticketing</strong>
        <p>面向企业级交易、库存、出行服务与智能调度的一体化票务平台。</p>
      </div>
      <div class="footer-links">
        <a href="/search" @click.prevent="navigate('/search')">机票预订</a>
        <a href="/orders" @click.prevent="navigate('/orders')">我的订单</a>
        <a href="/assistant" @click.prevent="navigate('/assistant')">智能助手</a>
      </div>
    </div>
  </footer>
</template>

<script setup>
import { navigate } from '../../router'
</script>
