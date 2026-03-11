<template>
  <section class="page-section stack-column" v-if="journey">
    <div class="card-surface stack-column">
      <div class="section-header">
        <div>
          <p class="eyebrow">Journey</p>
          <h1>{{ journey.display?.route || journey.order_no }}</h1>
          <p>{{ journey.display?.flight_display }} · {{ journey.display?.departure_date }} · {{ journey.display?.departure_time }} - {{ journey.display?.arrival_time }}</p>
        </div>
        <StatusBadge :status="journey.status" :label="journey.status" />
      </div>

      <div class="detail-grid">
        <div class="detail-card"><span class="info-label">已选座</span><strong>{{ journey.summary.active_seat_assignment_count }}</strong></div>
        <div class="detail-card"><span class="info-label">行李购买</span><strong>{{ journey.summary.active_baggage_purchase_count }}</strong></div>
        <div class="detail-card"><span class="info-label">已值机</span><strong>{{ journey.summary.checked_in_count }}</strong></div>
        <div class="detail-card"><span class="info-label">可值机旅客</span><strong>{{ journey.summary.eligible_active_ticket_count }}</strong></div>
      </div>

      <div class="helper-card order-next-action" v-if="journey.recommended_next_action">
        <div>
          <strong>建议下一步</strong>
          <p>{{ journey.recommended_next_action.label }}</p>
        </div>
        <button class="button button-primary button-small" @click="navigate(journey.recommended_next_action.path)">{{ journey.recommended_next_action.label }}</button>
      </div>

      <div class="action-grid">
        <button class="button button-primary" @click="navigate(`/journey/${journey.order_no}/seat`)">值机选座</button>
        <button class="button button-primary" @click="navigate(`/journey/${journey.order_no}/baggage`)">托运行李</button>
        <button class="button button-primary" @click="navigate(`/journey/${journey.order_no}/checkin`)">在线值机</button>
        <button class="button button-secondary" @click="navigate(`/journey/${journey.order_no}/boarding-pass`)">查看登机牌</button>
      </div>
    </div>

    <div class="card-surface stack-column">
      <div class="section-header compact">
        <div>
          <h2>旅客状态卡</h2>
          <p>按照旅客维度，把选座、托运、值机资格和登机牌串在一起查看。</p>
        </div>
      </div>
      <div class="passenger-grid">
        <article v-for="item in journey.passenger_cards || []" :key="item.order_passenger_id" class="journey-passenger-card">
          <div class="section-header compact">
            <div>
              <h3>{{ item.name }}</h3>
              <p>{{ item.passenger_type }}</p>
            </div>
            <span class="status-pill">{{ item.checkin?.status || (item.eligibility?.eligible ? '可值机' : '待值机') }}</span>
          </div>
          <div class="mini-kv-list">
            <div><span>座位</span><strong>{{ item.seat?.seat_display || '待选择' }}</strong></div>
            <div><span>托运</span><strong>{{ item.baggage?.pieces ? `${item.baggage.pieces} 件` : '未购买' }}</strong></div>
            <div><span>值机窗口</span><strong>{{ item.eligibility?.window_status || '—' }}</strong></div>
            <div><span>登机牌</span><strong>{{ item.checkin?.boarding_pass_no || '未生成' }}</strong></div>
          </div>
          <p class="subtle" v-if="item.eligibility?.reason">{{ item.eligibility.reason }}</p>
        </article>
      </div>
    </div>

    <div class="two-column-layout no-padding-top">
      <div class="card-surface stack-column">
        <div class="section-header compact"><div><h2>选座与托运概览</h2><p>帮助你在一个页面里看到当前已完成的 Journey 服务。</p></div></div>
        <table class="data-table">
          <thead><tr><th>旅客</th><th>座位</th><th>托运</th><th>状态</th></tr></thead>
          <tbody>
            <tr v-for="item in journey.passenger_cards || []" :key="item.order_passenger_id">
              <td>{{ item.name }}</td>
              <td>{{ item.seat?.seat_display || '—' }}</td>
              <td>{{ item.baggage?.pieces ? `${item.baggage.pieces} 件 / ${item.baggage.total_weight_kg}kg` : '—' }}</td>
              <td>{{ item.checkin?.status || item.eligibility?.window_status || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="stack-column">
        <div class="card-surface">
          <h3>值机窗口</h3>
          <pre>{{ pretty(journey.checkin_eligibility) }}</pre>
        </div>
        <div class="card-surface">
          <h3>当前登机牌</h3>
          <div v-if="!(journey.checkins || []).length" class="empty-state compact-empty"><strong>尚未生成登机牌</strong><p>完成值机后，登机牌会显示在这里。</p></div>
          <div v-else class="mini-list">
            <article v-for="item in journey.checkins || []" :key="item.boarding_pass_no" class="mini-list__item">
              <strong>{{ item.passenger_name }}</strong>
              <span>{{ item.boarding_pass_no }}</span>
              <small>座位 {{ item.seat_display || '待分配' }}</small>
            </article>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import StatusBadge from '../../components/client/StatusBadge.vue'
import { getJourneyOverview } from '../../api/journey'
import { useNoticeStore } from '../../stores/notice'
import { navigate, useRouteState } from '../../router'

const notices = useNoticeStore()
const routeState = useRouteState()
const journey = ref(null)

function pretty(value) {
  return JSON.stringify(value, null, 2)
}

async function loadJourney() {
  try {
    journey.value = await getJourneyOverview(routeState.params.orderNo)
  } catch (error) {
    notices.error('加载 Journey 失败', error.message)
  }
}

onMounted(loadJourney)
</script>
