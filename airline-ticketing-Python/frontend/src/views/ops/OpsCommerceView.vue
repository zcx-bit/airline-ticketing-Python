<template>
  <section class="page-section no-padding-top ops-page stack-column">
    <div class="section-header">
      <div>
        <p class="eyebrow">交易与库存</p>
        <h1>订单、支付与后续可执行动作</h1>
        <p>这轮把订单表升级成“可下钻”的运营台：不仅能看状态分布，还能直接打开订单 Drawer，检查支付、票号、Journey 与服务记录。</p>
      </div>
      <div class="button-row">
        <button class="button button-secondary" @click="loadAll">刷新全部</button>
      </div>
    </div>

    <div class="card-surface">
      <form class="inline-form" @submit.prevent="loadCommerce">
        <label class="field-label compact"><span>订单状态</span><select v-model="filters.status" class="field-input"><option value="">全部</option><option v-for="item in overview.filters?.status_options || []" :key="item.value" :value="item.value">{{ item.label }}</option></select></label>
        <label class="field-label compact grow"><span>订单关键字</span><input v-model="filters.keyword" class="field-input" placeholder="ORD / booking ref / member mobile" /></label>
        <button class="button button-primary">筛选</button>
      </form>
    </div>

    <div class="ops-stat-grid">
      <OpsStatCard title="订单总量" :value="overview.stats?.order_count || 0" subtitle="All orders" />
      <OpsStatCard title="待支付" :value="overview.stats?.pending_payment_count || 0" subtitle="需继续推进支付" />
      <OpsStatCard title="已出票" :value="overview.stats?.ticketed_count || 0" subtitle="Journey / 售后入口打开" />
      <OpsStatCard title="已退款" :value="overview.stats?.refunded_count || 0" subtitle="已结束订单" />
      <OpsStatCard title="支付成功" :value="overview.stats?.payment_success_count || 0" subtitle="Payment succeeded" />
    </div>

    <div class="card-surface stack-column">
      <div class="section-header compact">
        <div>
          <h2>订单列表</h2>
          <p>点击任一行可查看完整订单 Drawer；前台支付 / Journey / 退改签的联动痕迹都会在详情里看到。</p>
        </div>
        <span class="status-pill">{{ overview.orders?.total || 0 }} 条</span>
      </div>
      <div class="table-shell">
        <table class="ops-table ops-table--interactive">
          <thead><tr><th>订单</th><th>旅客账号</th><th>航班信息</th><th>金额</th><th>订单状态</th><th>动作</th></tr></thead>
          <tbody>
            <tr v-for="item in overview.orders?.items || []" :key="item.order_no" @click="openOrder(item.order_no)">
              <td><strong>{{ item.order_no }}</strong><br /><small>{{ item.booking_reference || '—' }}</small></td>
              <td>{{ item.member.mobile }}</td>
              <td>{{ item.display.flight_display }}<br /><small>{{ item.display.route }}</small></td>
              <td>{{ item.currency }} {{ item.total_amount }}</td>
              <td>{{ item.status_display }}<br /><small>{{ item.payment_status_display || item.payment_status || '—' }}</small></td>
              <td>
                <div class="tag-row">
                  <span class="status-pill" v-if="item.available_actions.can_continue_payment">继续支付</span>
                  <span class="status-pill" v-if="item.available_actions.can_enter_journey">Journey</span>
                  <span class="status-pill" v-if="item.available_actions.can_refund">退票</span>
                  <span class="status-pill" v-if="item.available_actions.can_change">改签</span>
                </div>
              </td>
            </tr>
            <tr v-if="!(overview.orders?.items || []).length"><td colspan="6"><EmptyState title="暂无订单" description="可以先到前台走一条 Search → Offer → Hold → Order 链路，再回来查看。" /></td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="card-surface stack-column">
      <div class="section-header compact"><div><h2>最近支付</h2><p>帮助你核对 payment intent、webhook 与最终订单状态是否一致。</p></div></div>
      <div class="table-shell">
        <table class="ops-table">
          <thead><tr><th>支付单号</th><th>订单</th><th>状态</th><th>金额</th><th>更新时间</th></tr></thead>
          <tbody>
            <tr v-for="item in payments" :key="item.payment_reference">
              <td><strong>{{ item.payment_reference }}</strong><br /><small>{{ item.provider_transaction_id || '—' }}</small></td>
              <td>{{ item.order_no || '—' }}</td>
              <td>{{ item.status }}</td>
              <td>{{ item.currency }} {{ item.expected_amount }}</td>
              <td>{{ item.updated_at }}</td>
            </tr>
            <tr v-if="!payments.length"><td colspan="5"><EmptyState title="暂无支付记录" description="支付链路跑起来后，这里会出现最近支付单。" /></td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <OpsDrawer v-model="drawerOpen" eyebrow="Order Detail" :title="orderDetail?.order?.order_no || '订单详情'" description="下钻查看订单状态时间线、支付、票号、Journey 与服务记录。">
      <div v-if="orderDetail" class="stack-column">
        <div class="detail-grid detail-grid--compact">
          <div class="detail-card"><span class="info-label">订单状态</span><strong>{{ orderDetail.order.status_display }}</strong></div>
          <div class="detail-card"><span class="info-label">旅客账号</span><strong>{{ orderDetail.member?.mobile || '—' }}</strong></div>
          <div class="detail-card"><span class="info-label">航班</span><strong>{{ orderDetail.display.flight_display }}</strong></div>
          <div class="detail-card"><span class="info-label">总金额</span><strong>{{ orderDetail.order.currency }} {{ orderDetail.order.total_amount }}</strong></div>
        </div>

        <div class="helper-card stack-column">
          <h3>时间线</h3>
          <div class="timeline-list">
            <article v-for="node in orderDetail.timeline || []" :key="node.key" class="timeline-item" :class="{ 'is-complete': node.completed }">
              <span class="timeline-dot"></span>
              <div><strong>{{ node.label }}</strong><p class="subtle">{{ node.at || '尚未完成' }}</p></div>
            </article>
          </div>
        </div>

        <div class="helper-card stack-column" v-if="orderDetail.payment">
          <h3>支付信息</h3>
          <div class="detail-grid detail-grid--compact">
            <div class="detail-card"><span class="info-label">支付状态</span><strong>{{ orderDetail.payment.status }}</strong></div>
            <div class="detail-card"><span class="info-label">支付单号</span><strong class="mono">{{ orderDetail.payment.payment_reference }}</strong></div>
            <div class="detail-card"><span class="info-label">Provider Txn</span><strong class="mono">{{ orderDetail.payment.provider_transaction_id || '—' }}</strong></div>
            <div class="detail-card"><span class="info-label">支付时间</span><strong>{{ orderDetail.payment.succeeded_at || '—' }}</strong></div>
          </div>
        </div>

        <div class="helper-card stack-column">
          <h3>乘机人与票号</h3>
          <table class="ops-table">
            <thead><tr><th>姓名</th><th>票号</th><th>状态</th><th>Journey</th></tr></thead>
            <tbody>
              <tr v-for="item in orderDetail.passenger_cards || []" :key="item.order_passenger_id">
                <td>{{ item.name }}<br /><small>{{ item.passenger_type_display }}</small></td>
                <td>{{ item.ticket_number || '—' }}</td>
                <td>{{ item.ticket_status_display || '—' }}</td>
                <td>座位 {{ item.seat || '—' }} / 值机 {{ item.checkin?.status || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="helper-card stack-column">
          <h3>服务记录</h3>
          <div v-if="!(orderDetail.service_records || []).length" class="empty-state compact-empty"><strong>暂无服务记录</strong><p>退款 / 改签会在这里留下审计痕迹。</p></div>
          <table v-else class="ops-table">
            <thead><tr><th>服务单号</th><th>类型</th><th>状态</th><th>金额</th></tr></thead>
            <tbody>
              <tr v-for="item in orderDetail.service_records || []" :key="item.service_no">
                <td>{{ item.service_no }}</td>
                <td>{{ item.service_type_display }}</td>
                <td>{{ item.status_display }}</td>
                <td>{{ item.currency }} {{ item.refund_amount || item.additional_collection_amount || 0 }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </OpsDrawer>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import EmptyState from '../../components/client/EmptyState.vue'
import OpsDrawer from '../../components/ops/OpsDrawer.vue'
import OpsStatCard from '../../components/ops/OpsStatCard.vue'
import { getOpsCommerceOverview, getOpsOrderDetail, listOpsPayments } from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const overview = reactive({ filters: {}, orders: { items: [] }, stats: {} })
const filters = reactive({ status: '', keyword: '' })
const payments = ref([])
const drawerOpen = ref(false)
const orderDetail = ref(null)

async function loadCommerce() {
  const payload = await getOpsCommerceOverview(filters)
  Object.assign(overview, payload)
}

async function loadPayments() {
  payments.value = await listOpsPayments({ limit: 20 })
}

async function loadAll() {
  try {
    await Promise.all([loadCommerce(), loadPayments()])
  } catch (error) {
    notices.error('交易与库存加载失败', error.message)
  }
}

async function openOrder(orderNo) {
  try {
    orderDetail.value = await getOpsOrderDetail(orderNo)
    drawerOpen.value = true
  } catch (error) {
    notices.error('订单详情加载失败', error.message)
  }
}

onMounted(loadAll)
</script>
