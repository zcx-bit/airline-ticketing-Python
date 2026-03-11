<template>
  <section class="page-section no-padding-top ops-page stack-column">
    <div class="section-header">
      <div>
        <p class="eyebrow">运营总览</p>
        <h1>运营概览：交易、服务与 Journey 一屏掌握</h1>
        <p>聚合核心指标、最近动态与快捷入口，支持快速定位问题与处理日常运营任务。</p>
      </div>
      <button class="button button-secondary" @click="loadData">刷新</button>
    </div>

    <div class="ops-stat-grid">
      <OpsStatCard v-for="card in cards" :key="card.title" :title="card.title" :value="card.value" :subtitle="card.subtitle" :href="card.href" />
    </div>

    <div class="two-column-layout ops-two-column">
      <div class="card-surface">
        <div class="section-header compact">
          <div><h2>最近订单</h2><p>串起 Search → Offer → Hold → Order → Payment → Ticketing 的主链路状态。</p></div>
        </div>
        <div class="table-shell">
          <table class="ops-table">
            <thead><tr><th>订单号</th><th>航班</th><th>金额</th><th>状态</th><th>旅客</th></tr></thead>
            <tbody>
              <tr v-for="item in dashboard.recent_orders || []" :key="item.order_no">
                <td>{{ item.order_no }}</td>
                <td>{{ item.display.flight_display }}<br /><small>{{ item.display.route }}</small></td>
                <td>{{ item.currency }} {{ item.total_amount }}</td>
                <td><span class="status-pill">{{ item.status_display }}</span></td>
                <td>{{ item.member.mobile }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="stack-column">
        <div class="card-surface">
          <div class="section-header compact"><div><h2>快捷入口</h2><p>继续处理最常见的运营任务。</p></div></div>
          <div class="ops-shortcuts">
            <button v-for="shortcut in dashboard.shortcuts || []" :key="shortcut.href" class="route-card ops-shortcut" @click="navigate(shortcut.href)">
              <strong>{{ shortcut.title }}</strong>
              <span>{{ shortcut.description }}</span>
            </button>
          </div>
        </div>
        <div class="card-surface">
          <div class="section-header compact"><div><h2>近期值机</h2><p>Journey 侧最直接的客流信号。</p></div></div>
          <div class="mini-list">
            <article v-for="item in dashboard.recent_checkins || []" :key="item.boarding_pass_no" class="mini-list__item">
              <strong>{{ item.passenger_name }}</strong>
              <span>{{ item.boarding_pass_no }}</span>
              <small>座位 {{ item.seat_display || '待定' }}</small>
            </article>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive, computed } from 'vue'
import OpsStatCard from '../../components/ops/OpsStatCard.vue'
import { getOpsDashboard } from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'
import { navigate } from '../../router'

const notices = useNoticeStore()
const dashboard = reactive({})
const cards = computed(() => dashboard.cards || [])

async function loadData() {
  try {
    Object.assign(dashboard, await getOpsDashboard())
  } catch (error) {
    notices.error('后台总览加载失败', error.message)
  }
}

onMounted(loadData)
</script>
