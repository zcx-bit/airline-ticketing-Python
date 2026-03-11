<template>
  <section class="page-section">
    <div class="card-surface">
      <div class="section-header">
        <div>
          <h1>我的订单</h1>
          <p>订单列表页承担“售后与 Journey 的统一入口”角色。</p>
        </div>
        <button class="button button-secondary" @click="loadOrders">刷新订单</button>
      </div>

      <div v-if="loading" class="skeleton-block">正在加载订单…</div>
      <div v-else-if="!orders.length">
        <EmptyState title="还没有订单" description="先去搜索航班并完成一次预订流程吧。" button-text="去搜索" @action="() => navigate('/search')" />
      </div>
      <div v-else class="order-list">
        <article v-for="order in orders" :key="order.order_no" class="order-list-item">
          <div>
            <p class="eyebrow">{{ order.order_no }}</p>
            <h3>{{ order.flight_snapshot.origin.city }} → {{ order.flight_snapshot.destination.city }}</h3>
            <p class="subtle">{{ order.flight_snapshot.flight_display }} · {{ order.flight_snapshot.departure_date }}</p>
          </div>
          <div class="order-list-item__meta">
            <StatusBadge :status="order.status" :label="order.status_display" />
            <strong>{{ formatCurrency(order.total_amount, order.currency) }}</strong>
            <button class="button button-secondary" @click="navigate(`/orders/${order.order_no}`)">查看详情</button>
          </div>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import StatusBadge from '../../components/client/StatusBadge.vue'
import EmptyState from '../../components/client/EmptyState.vue'
import { listOrders } from '../../api/orders'
import { useNoticeStore } from '../../stores/notice'
import { formatCurrency } from '../../utils/formatters'
import { navigate } from '../../router'

const notices = useNoticeStore()
const orders = ref([])
const loading = ref(false)

async function loadOrders() {
  loading.value = true
  try {
    orders.value = await listOrders()
  } catch (error) {
    notices.error('加载订单失败', error.message)
  } finally {
    loading.value = false
  }
}

onMounted(loadOrders)
</script>
