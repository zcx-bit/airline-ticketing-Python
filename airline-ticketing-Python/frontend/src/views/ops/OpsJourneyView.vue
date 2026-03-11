<template>
  <section class="page-section no-padding-top ops-page stack-column">
    <div class="section-header">
      <div>
        <p class="eyebrow">Journey 运营</p>
        <h1>值机、选座、托运和登机牌状态</h1>
        <p>这里已经从单纯的 overview 升级成 Journey 运营工作台：可以分模块观察 seat assignment、check-in、baggage purchase 的最新状态。</p>
      </div>
      <div class="button-row">
        <button class="button button-secondary" @click="loadAll">刷新全部</button>
      </div>
    </div>

    <div class="ops-stat-grid">
      <OpsStatCard title="有效座位分配" :value="overview.stats?.active_seat_assignments || 0" subtitle="SeatAssignment ACTIVE" />
      <OpsStatCard title="已值机" :value="overview.stats?.checkin_count || 0" subtitle="CheckinRecord" />
      <OpsStatCard title="托运购买" :value="overview.stats?.baggage_purchase_count || 0" subtitle="BaggagePurchase" />
      <OpsStatCard title="登机牌" :value="overview.stats?.boarding_pass_count || 0" subtitle="Boarding pass generated" />
    </div>

    <div class="card-surface stack-column">
      <OpsTabNav v-model="activeTab" :items="tabItems" />
      <form class="inline-form" @submit.prevent="reloadActiveTab">
        <label class="field-label compact grow"><span>关键字</span><input v-model="filters[activeTab].keyword" class="field-input" :placeholder="activeTab === 'seats' ? '订单号 / 旅客姓名 / 票号' : activeTab === 'checkins' ? '订单号 / 旅客姓名 / 登机牌号' : '订单号 / 旅客姓名'" /></label>
        <label class="field-label compact"><span>状态</span><input v-model="filters[activeTab].status" class="field-input" placeholder="留空表示全部" /></label>
        <button class="button button-primary">查询</button>
      </form>
    </div>

    <div class="card-surface stack-column">
      <div class="section-header compact">
        <div>
          <h2>{{ activeMeta.label }}</h2>
          <p>{{ activeMeta.description }}</p>
        </div>
        <span class="status-pill">{{ activeItems.length }} 条</span>
      </div>

      <div class="table-shell">
        <table class="ops-table ops-table--interactive">
          <thead>
            <tr v-if="activeTab === 'seats'"><th>订单 / 旅客</th><th>座位</th><th>来源</th><th>费用</th><th>状态</th></tr>
            <tr v-else-if="activeTab === 'checkins'"><th>订单 / 旅客</th><th>登机牌</th><th>座位</th><th>渠道</th><th>状态</th></tr>
            <tr v-else><th>订单 / 旅客</th><th>件数 / 重量</th><th>金额</th><th>状态</th><th>时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in activeItems" :key="activeTab === 'checkins' ? item.boarding_pass_no : item.id" @click="openDetail(item)">
              <template v-if="activeTab === 'seats'">
                <td>{{ item.order_no || '—' }}<br /><small>{{ item.passenger_name }}</small></td>
                <td>{{ item.seat_display }}</td>
                <td>{{ item.source }}</td>
                <td>{{ item.currency }} {{ item.fee_amount }}</td>
                <td>{{ item.status }}</td>
              </template>
              <template v-else-if="activeTab === 'checkins'">
                <td>{{ item.order_no || '—' }}<br /><small>{{ item.passenger_name }}</small></td>
                <td>{{ item.boarding_pass_no }}</td>
                <td>{{ item.seat_display || '—' }}</td>
                <td>{{ item.channel }}</td>
                <td>{{ item.status }}</td>
              </template>
              <template v-else>
                <td>{{ item.order_no || '—' }}<br /><small>{{ item.passenger_name }}</small></td>
                <td>{{ item.pieces }} 件 / {{ item.total_weight_kg }} kg</td>
                <td>{{ item.currency }} {{ item.amount }}</td>
                <td>{{ item.status }}</td>
                <td>{{ item.purchased_at }}</td>
              </template>
            </tr>
            <tr v-if="!activeItems.length"><td colspan="5"><EmptyState title="暂无 Journey 数据" description="可先在前台完成值机 / 选座 / 托运，再回来查看。" /></td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <OpsDrawer v-model="drawerOpen" eyebrow="Journey Detail" :title="drawerTitle" description="查看当前记录的详细载荷。">
      <div v-if="drawerItem" class="stack-column">
        <pre>{{ pretty(drawerItem) }}</pre>
      </div>
    </OpsDrawer>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import EmptyState from '../../components/client/EmptyState.vue'
import OpsDrawer from '../../components/ops/OpsDrawer.vue'
import OpsStatCard from '../../components/ops/OpsStatCard.vue'
import OpsTabNav from '../../components/ops/OpsTabNav.vue'
import { getOpsJourneyOverview, listOpsBaggagePurchases, listOpsCheckins, listOpsSeatAssignments } from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const activeTab = ref('seats')
const overview = reactive({ stats: {} })
const buckets = reactive({ seats: [], checkins: [], baggage: [] })
const filters = reactive({
  seats: { keyword: '', status: '' },
  checkins: { keyword: '', status: '' },
  baggage: { keyword: '', status: '' }
})
const drawerOpen = ref(false)
const drawerItem = ref(null)

const tabItems = [
  { key: 'seats', label: '选座记录', desc: 'SeatAssignment' },
  { key: 'checkins', label: '值机记录', desc: 'CheckinRecord' },
  { key: 'baggage', label: '托运购买', desc: 'BaggagePurchase' }
]

const activeMeta = computed(() => ({
  seats: { label: '最近座位分配', description: '核对 seat-level Journey 状态与订单状态是否一致。' },
  checkins: { label: '最近值机', description: '确认自动配座与登机牌生成是否正常。' },
  baggage: { label: '最近托运', description: '观察托运购买与退改签联动后的 void/refund 状态。' }
}[activeTab.value]))
const activeItems = computed(() => buckets[activeTab.value] || [])
const drawerTitle = computed(() => {
  if (!drawerItem.value) return 'Journey 详情'
  if (activeTab.value === 'checkins') return drawerItem.value.boarding_pass_no
  if (activeTab.value === 'seats') return `${drawerItem.value.passenger_name} · ${drawerItem.value.seat_display}`
  return `${drawerItem.value.passenger_name} · ${drawerItem.value.pieces}件行李`
})

function pretty(value) {
  return JSON.stringify(value, null, 2)
}

async function loadOverview() {
  Object.assign(overview, await getOpsJourneyOverview())
}

async function reloadActiveTab() {
  if (activeTab.value === 'seats') buckets.seats = await listOpsSeatAssignments(filters.seats)
  if (activeTab.value === 'checkins') buckets.checkins = await listOpsCheckins(filters.checkins)
  if (activeTab.value === 'baggage') buckets.baggage = await listOpsBaggagePurchases(filters.baggage)
}

async function loadAll() {
  try {
    await Promise.all([
      loadOverview(),
      listOpsSeatAssignments(filters.seats).then((payload) => { buckets.seats = payload }),
      listOpsCheckins(filters.checkins).then((payload) => { buckets.checkins = payload }),
      listOpsBaggagePurchases(filters.baggage).then((payload) => { buckets.baggage = payload })
    ])
  } catch (error) {
    notices.error('Journey 运营数据加载失败', error.message)
  }
}

function openDetail(item) {
  drawerItem.value = item
  drawerOpen.value = true
}

onMounted(loadAll)
</script>
