<template>
  <section class="page-section two-column-layout">
    <div class="card-surface">
      <div class="section-header">
        <div>
          <h1>在线选座</h1>
          <p>这里直接调用 Journey 的 seat map / select / release 能力。</p>
        </div>
      </div>
      <div class="button-row">
        <button class="button button-secondary" @click="loadSeatMap">刷新座位图</button>
      </div>
      <SeatMapGrid :seat-map="seatMap" @select="pickSeat" />
    </div>

    <div class="stack-column">
      <div class="card-surface">
        <h3>旅客</h3>
        <label>
          当前旅客
          <select v-model="selectedPassengerId">
            <option value="">请选择旅客</option>
            <option v-for="item in passengerOptions" :key="item.id" :value="String(item.id)">{{ item.name }}</option>
          </select>
        </label>
      </div>
      <div class="card-surface" v-if="latestAction">
        <h3>最近一次操作</h3>
        <pre>{{ pretty(latestAction) }}</pre>
      </div>
      <div class="card-surface" v-if="seatMap?.assignments?.length">
        <h3>当前已选座</h3>
        <div class="stack-list">
          <div v-for="assignment in seatMap.assignments" :key="assignment.id" class="inline-between">
            <span>{{ assignment.passenger_name }} · {{ assignment.seat_display }}</span>
            <button class="button-link danger-link" @click="releasePassengerSeat(assignment.order_passenger)">释放</button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import SeatMapGrid from '../../components/client/SeatMapGrid.vue'
import { getSeatMap, releaseSeat, selectSeat } from '../../api/journey'
import { getOrder } from '../../api/orders'
import { useNoticeStore } from '../../stores/notice'
import { useRouteState } from '../../router'

const notices = useNoticeStore()
const routeState = useRouteState()
const seatMap = ref(null)
const orderDetail = ref(null)
const selectedPassengerId = ref('')
const latestAction = ref(null)
const pretty = (value) => JSON.stringify(value, null, 2)

const passengerOptions = computed(() => orderDetail.value?.passengers || [])

async function loadSeatMap() {
  try {
    seatMap.value = await getSeatMap(routeState.params.orderNo)
  } catch (error) {
    notices.error('加载座位图失败', error.message)
  }
}

async function loadOrder() {
  try {
    orderDetail.value = await getOrder(routeState.params.orderNo)
    if (!selectedPassengerId.value && orderDetail.value.passengers.length) {
      selectedPassengerId.value = String(orderDetail.value.passengers[0].id)
    }
  } catch (error) {
    notices.error('加载订单失败', error.message)
  }
}

async function pickSeat(seat) {
  if (!selectedPassengerId.value) {
    notices.error('请先选择旅客')
    return
  }
  try {
    latestAction.value = await selectSeat(routeState.params.orderNo, {
      order_passenger_id: Number(selectedPassengerId.value),
      seat_layout_id: seat.seat_layout_id
    })
    notices.success('选座成功', seat.seat_display)
    await loadSeatMap()
  } catch (error) {
    notices.error('选座失败', error.message)
  }
}

async function releasePassengerSeat(orderPassengerId) {
  try {
    latestAction.value = await releaseSeat(routeState.params.orderNo, {
      order_passenger_id: orderPassengerId,
      reason: 'released from client page'
    })
    notices.success('座位已释放')
    await loadSeatMap()
  } catch (error) {
    notices.error('释放座位失败', error.message)
  }
}

onMounted(async () => {
  await loadOrder()
  await loadSeatMap()
})
</script>
