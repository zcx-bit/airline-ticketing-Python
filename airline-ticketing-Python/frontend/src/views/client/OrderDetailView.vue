<template>
  <section class="page-section stack-column" v-if="summary">
    <div class="card-surface stack-column">
      <div class="section-header">
        <div>
          <p class="eyebrow">订单详情</p>
          <h1>{{ summary.display.route }}</h1>
          <p>{{ summary.display.flight_display }} · {{ summary.order.order_no }} · 预订参考号 {{ summary.order.booking_reference || '待生成' }}</p>
        </div>
        <StatusBadge :status="summary.order.status" :label="summary.order.status_display" />
      </div>

      <div class="detail-grid">
        <div class="detail-card"><span class="info-label">出发日期</span><strong>{{ summary.display.departure_date }}</strong></div>
        <div class="detail-card"><span class="info-label">时间</span><strong>{{ summary.display.departure_time }} - {{ summary.display.arrival_time }}</strong></div>
        <div class="detail-card"><span class="info-label">舱位</span><strong>{{ summary.display.cabin_class }}</strong></div>
        <div class="detail-card"><span class="info-label">总金额</span><strong>{{ formatCurrency(summary.order.total_amount, summary.order.currency) }}</strong></div>
      </div>

      <div class="button-row">
        <button v-if="summary.available_actions.can_continue_payment" class="button button-primary" @click="navigate(`/booking/pay/${summary.order.order_no}`)">继续支付</button>
        <button v-if="summary.available_actions.can_enter_journey" class="button button-primary" @click="navigate(`/journey/${summary.order.order_no}`)">进入出行服务</button>
        <button v-if="summary.available_actions.can_refund" class="button button-secondary" @click="navigate(`/orders/${summary.order.order_no}/refund`)">退票</button>
        <button v-if="summary.available_actions.can_change" class="button button-secondary" @click="navigate(`/orders/${summary.order.order_no}/change`)">改签</button>
      </div>

      <div v-if="summary.recommended_next_action" class="helper-card order-next-action">
        <div>
          <strong>推荐下一步</strong>
          <p>{{ summary.recommended_next_action.label }}</p>
        </div>
        <button class="button button-primary button-small" @click="navigate(summary.recommended_next_action.path)">{{ summary.recommended_next_action.label }}</button>
      </div>
    </div>

    <div class="card-surface stack-column">
      <div class="section-header compact">
        <div>
          <h2>订单时间线</h2>
          <p>将支付、库存确认、出票与后续出行服务串在一起看。</p>
        </div>
      </div>
      <div class="timeline-list timeline-list--horizontal">
        <article v-for="node in summary.timeline || []" :key="node.key" class="timeline-item" :class="{ 'is-complete': node.completed }">
          <span class="timeline-dot"></span>
          <div>
            <strong>{{ node.label }}</strong>
            <p class="subtle">{{ node.at || '尚未完成' }}</p>
          </div>
        </article>
      </div>
    </div>

    <div class="two-column-layout no-padding-top order-detail-layout">
      <div class="stack-column">
        <div class="card-surface stack-column">
          <div class="section-header compact">
            <div>
              <h2>乘机人与票号</h2>
              <p>这里把票号、座位、值机和托运状态合成到旅客维度查看。</p>
            </div>
          </div>
          <div class="passenger-grid">
            <article v-for="item in summary.passenger_cards || []" :key="item.order_passenger_id" class="journey-passenger-card">
              <div class="section-header compact">
                <div>
                  <h3>{{ item.name }}</h3>
                  <p>{{ item.passenger_type_display }}</p>
                </div>
                <span class="status-pill">{{ item.ticket_status_display || '未出票' }}</span>
              </div>
              <div class="mini-kv-list">
                <div><span>票号</span><strong class="mono">{{ item.ticket_number || '—' }}</strong></div>
                <div><span>座位</span><strong>{{ item.seat || '待选择' }}</strong></div>
                <div><span>值机</span><strong>{{ item.checkin?.status || '未值机' }}</strong></div>
                <div><span>托运</span><strong>{{ item.baggage?.pieces ? `${item.baggage.pieces} 件` : '未购买' }}</strong></div>
              </div>
            </article>
          </div>
        </div>

        <div class="card-surface stack-column">
          <div class="section-header compact">
            <div>
              <h2>服务记录</h2>
              <p>退票 / 改签动作会留在这里，方便核对售后链路。</p>
            </div>
          </div>
          <div v-if="!(summary.service_records || []).length" class="empty-state compact-empty">
            <strong>暂无服务记录</strong>
            <p>当你完成退票或改签后，这里会出现对应服务单。</p>
          </div>
          <div v-else class="service-record-list">
            <article v-for="item in summary.service_records || []" :key="item.service_no" class="service-record-item stacked-service-item">
              <div>
                <strong>{{ item.service_type_display }}</strong>
                <p class="subtle">{{ item.service_no }}</p>
              </div>
              <div class="mini-kv-list">
                <div><span>状态</span><strong>{{ item.status_display }}</strong></div>
                <div><span>金额</span><strong>{{ item.currency }} {{ item.refund_amount || item.additional_collection_amount || 0 }}</strong></div>
              </div>
            </article>
          </div>
        </div>
      </div>

      <div class="stack-column">
        <div class="card-surface">
          <h3>付款信息</h3>
          <div class="mini-kv-list">
            <div><span>支付状态</span><strong>{{ summary.order.payment?.status || '-' }}</strong></div>
            <div><span>支付单号</span><strong class="mono">{{ summary.order.payment?.payment_reference || '-' }}</strong></div>
            <div><span>支付完成</span><strong>{{ summary.order.payment?.succeeded_at || '—' }}</strong></div>
            <div><span>联系人</span><strong>{{ summary.order.contact_name }} / {{ summary.order.contact_mobile }}</strong></div>
          </div>
        </div>

        <div class="card-surface" v-if="summary.journey_snapshot">
          <h3>Journey 快照</h3>
          <div class="mini-kv-list">
            <div><span>已选座</span><strong>{{ summary.journey_snapshot.summary?.active_seat_assignment_count || 0 }}</strong></div>
            <div><span>托运购买</span><strong>{{ summary.journey_snapshot.summary?.active_baggage_purchase_count || 0 }}</strong></div>
            <div><span>已值机</span><strong>{{ summary.journey_snapshot.summary?.checked_in_count || 0 }}</strong></div>
            <div><span>可值机</span><strong>{{ summary.journey_snapshot.summary?.eligible_active_ticket_count || 0 }}</strong></div>
          </div>
          <button class="button button-secondary top-gap" @click="navigate(`/journey/${summary.order.order_no}`)">查看 Journey 总览</button>
        </div>

        <div class="card-surface">
          <h3>票规快照</h3>
          <pre>{{ pretty(summary.order.fare_rules_snapshot) }}</pre>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import StatusBadge from '../../components/client/StatusBadge.vue'
import { getOrderSummary } from '../../api/orders'
import { useNoticeStore } from '../../stores/notice'
import { formatCurrency } from '../../utils/formatters'
import { navigate, useRouteState } from '../../router'

const notices = useNoticeStore()
const routeState = useRouteState()
const summary = ref(null)

function pretty(value) {
  return JSON.stringify(value, null, 2)
}

async function loadSummary() {
  try {
    summary.value = await getOrderSummary(routeState.params.orderNo)
  } catch (error) {
    notices.error('加载订单详情失败', error.message)
  }
}

onMounted(loadSummary)
</script>
