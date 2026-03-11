<template>
  <section class="page-section no-padding-top ops-page stack-column">
    <div class="section-header">
      <div>
        <p class="eyebrow">基础数据管理</p>
        <h1>机场、航线、机型、航班模板与每日实例</h1>
        <p>这一页已经从“只读概览”升级成真正可运营维护的基础数据面板。前台搜索、报价、Journey、动态定价都从这里长出来。</p>
      </div>
      <div class="button-row">
        <button class="button button-secondary" @click="loadAll">刷新全部</button>
        <button class="button button-primary" @click="startCreate">新建 {{ activeMeta.label }}</button>
      </div>
    </div>

    <div class="ops-stat-grid">
      <OpsStatCard title="机场" :value="overview.stats?.airport_count || 0" subtitle="Airport master" />
      <OpsStatCard title="航线" :value="overview.stats?.route_count || 0" subtitle="Directional routes" />
      <OpsStatCard title="航班模板" :value="overview.stats?.flight_count || 0" subtitle="Scheduled flight templates" />
      <OpsStatCard title="每日实例" :value="overview.stats?.flight_instance_count || 0" subtitle="FlightInstance" />
      <OpsStatCard title="机型" :value="overview.stats?.aircraft_count || 0" subtitle="Aircraft types" />
      <OpsStatCard title="乘机人" :value="overview.stats?.passenger_count || 0" subtitle="Passenger master" />
    </div>

    <div class="card-surface stack-column">
      <OpsTabNav v-model="activeTab" :items="tabItems" />
      <form class="inline-form" @submit.prevent="reloadActiveTab">
        <label class="field-label compact grow">
          <span>{{ activeMeta.label }}筛选</span>
          <input v-model="filters[activeTab].q" class="field-input" :placeholder="activeMeta.searchPlaceholder" />
        </label>
        <button class="button button-primary">查询</button>
      </form>
    </div>

    <div class="two-column-layout ops-three-column">
      <div class="card-surface stack-column">
        <div class="section-header compact">
          <div>
            <h2>{{ activeMeta.label }}列表</h2>
            <p>{{ activeMeta.description }}</p>
          </div>
          <span class="status-pill">{{ activeItems.length }} 条</span>
        </div>

        <div class="table-shell">
          <table class="ops-table ops-table--interactive">
            <thead>
              <tr v-if="activeTab === 'airports'"><th>IATA</th><th>城市 / 名称</th><th>时区</th></tr>
              <tr v-else-if="activeTab === 'routes'"><th>航线</th><th>距离</th><th>倍率</th></tr>
              <tr v-else-if="activeTab === 'aircraft'"><th>机型</th><th>制造商</th><th>座位</th></tr>
              <tr v-else-if="activeTab === 'flights'"><th>航班</th><th>航线 / 机型</th><th>计划时间</th></tr>
              <tr v-else><th>实例</th><th>日期</th><th>状态</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in activeItems" :key="item.id" :class="{ 'is-active': selectedId === item.id }" @click="selectItem(item)">
                <template v-if="activeTab === 'airports'">
                  <td><strong>{{ item.iata_code }}</strong></td>
                  <td>{{ item.city || '—' }}<br /><small>{{ item.name }}</small></td>
                  <td>{{ item.timezone || '—' }}</td>
                </template>
                <template v-else-if="activeTab === 'routes'">
                  <td><strong>{{ item.origin_iata }} → {{ item.destination_iata }}</strong></td>
                  <td>{{ item.distance_km || '—' }} km</td>
                  <td>M {{ item.market_multiplier }} / D {{ item.directional_bias_multiplier }}</td>
                </template>
                <template v-else-if="activeTab === 'aircraft'">
                  <td><strong>{{ item.code }}</strong></td>
                  <td>{{ item.manufacturer || '—' }}<br /><small>{{ item.model || '—' }}</small></td>
                  <td>{{ item.seat_capacity || '—' }}</td>
                </template>
                <template v-else-if="activeTab === 'flights'">
                  <td><strong>{{ item.airline_code }}{{ item.flight_no }}</strong></td>
                  <td>{{ item.origin }} → {{ item.destination }}<br /><small>{{ item.aircraft_code }}</small></td>
                  <td>{{ item.scheduled_departure_time }} - {{ item.scheduled_arrival_time }}</td>
                </template>
                <template v-else>
                  <td><strong>{{ item.flight_display }}</strong></td>
                  <td>{{ item.departure_date }}</td>
                  <td>{{ item.status }}</td>
                </template>
              </tr>
              <tr v-if="!activeItems.length">
                <td :colspan="3">
                  <EmptyState title="当前没有数据" description="可以切换筛选条件，或者新建一条基础数据。" />
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card-surface stack-column">
        <div class="section-header compact">
          <div>
            <h2>{{ selectedId ? '编辑' : '新建' }}{{ activeMeta.label }}</h2>
            <p>{{ selectedId ? '修改后会立即影响后台与前台展示。' : '建议先从机场 / 航线 / 机型开始维护。' }}</p>
          </div>
          <div class="button-row">
            <button class="button button-secondary button-small" @click="resetDraft">重置</button>
            <button v-if="selectedId" class="button button-secondary button-small danger-link" @click="removeCurrent">删除</button>
          </div>
        </div>

        <div v-if="activeTab === 'airports'" class="stack-column">
          <label class="field-label"><span>IATA Code</span><input v-model="draftAirport.iata_code" maxlength="3" class="field-input" placeholder="SFO" /></label>
          <label class="field-label"><span>机场名称</span><input v-model="draftAirport.name" class="field-input" placeholder="San Francisco International Airport" /></label>
          <div class="two-col-grid">
            <label class="field-label"><span>城市</span><input v-model="draftAirport.city" class="field-input" placeholder="San Francisco" /></label>
            <label class="field-label"><span>国家</span><input v-model="draftAirport.country" class="field-input" placeholder="United States" /></label>
          </div>
          <label class="field-label"><span>时区</span><input v-model="draftAirport.timezone" class="field-input" placeholder="America/Los_Angeles" /></label>
        </div>

        <div v-else-if="activeTab === 'routes'" class="stack-column">
          <div class="two-col-grid">
            <label class="field-label"><span>出发机场</span><select v-model="draftRoute.origin" class="field-input"><option :value="null">请选择</option><option v-for="item in buckets.airports" :key="item.id" :value="item.id">{{ item.iata_code }} · {{ item.city || item.name }}</option></select></label>
            <label class="field-label"><span>到达机场</span><select v-model="draftRoute.destination" class="field-input"><option :value="null">请选择</option><option v-for="item in buckets.airports" :key="item.id" :value="item.id">{{ item.iata_code }} · {{ item.city || item.name }}</option></select></label>
          </div>
          <div class="three-col-grid">
            <label class="field-label"><span>距离 km</span><input v-model.number="draftRoute.distance_km" type="number" min="0" class="field-input" /></label>
            <label class="field-label"><span>市场倍率</span><input v-model="draftRoute.market_multiplier" class="field-input" /></label>
            <label class="field-label"><span>方向偏置</span><input v-model="draftRoute.directional_bias_multiplier" class="field-input" /></label>
          </div>
          <div class="three-col-grid">
            <label class="field-label"><span>周末倍率</span><input v-model="draftRoute.weekend_multiplier" class="field-input" /></label>
            <label class="field-label"><span>基础票价/km</span><input v-model="draftRoute.base_fare_per_km" class="field-input" /></label>
            <label class="field-label"><span>启用</span><select v-model="draftRoute.active" class="field-input"><option :value="true">启用</option><option :value="false">停用</option></select></label>
          </div>
          <div class="two-col-grid">
            <label class="field-label"><span>机场税费</span><input v-model="draftRoute.base_airport_fee" class="field-input" /></label>
            <label class="field-label"><span>燃油附加费</span><input v-model="draftRoute.fuel_surcharge" class="field-input" /></label>
          </div>
        </div>

        <div v-else-if="activeTab === 'aircraft'" class="stack-column">
          <label class="field-label"><span>机型编码</span><input v-model="draftAircraft.code" class="field-input" placeholder="A321MIX" /></label>
          <div class="two-col-grid">
            <label class="field-label"><span>制造商</span><input v-model="draftAircraft.manufacturer" class="field-input" /></label>
            <label class="field-label"><span>机型名称</span><input v-model="draftAircraft.model" class="field-input" /></label>
          </div>
          <label class="field-label"><span>座位容量</span><input v-model.number="draftAircraft.seat_capacity" type="number" min="0" class="field-input" /></label>
        </div>

        <div v-else-if="activeTab === 'flights'" class="stack-column">
          <div class="two-col-grid">
            <label class="field-label"><span>航司代码</span><input v-model="draftFlight.airline_code" class="field-input" placeholder="OA" /></label>
            <label class="field-label"><span>航班号</span><input v-model="draftFlight.flight_no" class="field-input" placeholder="1001" /></label>
          </div>
          <div class="two-col-grid">
            <label class="field-label"><span>航线</span><select v-model="draftFlight.route" class="field-input"><option :value="null">请选择</option><option v-for="item in buckets.routes" :key="item.id" :value="item.id">{{ item.origin_iata }} → {{ item.destination_iata }}</option></select></label>
            <label class="field-label"><span>机型</span><select v-model="draftFlight.aircraft" class="field-input"><option :value="null">请选择</option><option v-for="item in buckets.aircraft" :key="item.id" :value="item.id">{{ item.code }}</option></select></label>
          </div>
          <div class="three-col-grid">
            <label class="field-label"><span>起飞时刻</span><input v-model="draftFlight.scheduled_departure_time" type="time" class="field-input" /></label>
            <label class="field-label"><span>到达时刻</span><input v-model="draftFlight.scheduled_arrival_time" type="time" class="field-input" /></label>
            <label class="field-label"><span>运行掩码</span><input v-model="draftFlight.days_of_week" class="field-input" placeholder="1111111" /></label>
          </div>
          <label class="field-label"><span>启用</span><select v-model="draftFlight.active" class="field-input"><option :value="true">启用</option><option :value="false">停用</option></select></label>
        </div>

        <div v-else class="stack-column">
          <label class="field-label"><span>航班模板</span><select v-model="draftInstance.flight" class="field-input"><option :value="null">请选择</option><option v-for="item in buckets.flights" :key="item.id" :value="item.id">{{ item.airline_code }}{{ item.flight_no }} · {{ item.origin }} → {{ item.destination }}</option></select></label>
          <div class="two-col-grid">
            <label class="field-label"><span>出发日期</span><input v-model="draftInstance.departure_date" type="date" class="field-input" /></label>
            <label class="field-label"><span>状态</span><select v-model="draftInstance.status" class="field-input"><option value="SCHEDULED">SCHEDULED</option><option value="CANCELLED">CANCELLED</option></select></label>
          </div>
        </div>

        <div class="button-row top-gap">
          <button class="button button-primary" @click="saveCurrent" :disabled="saving || !canSave">{{ saving ? '保存中...' : (selectedId ? '保存修改' : '创建数据') }}</button>
          <button class="button button-secondary" @click="reloadActiveTab">只刷新当前列表</button>
        </div>
        <p v-if="validationMessage" class="subtle top-gap">{{ validationMessage }}</p>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import EmptyState from '../../components/client/EmptyState.vue'
import OpsStatCard from '../../components/ops/OpsStatCard.vue'
import OpsTabNav from '../../components/ops/OpsTabNav.vue'
import {
  createOpsAircraft,
  createOpsAirport,
  createOpsFlight,
  createOpsFlightInstance,
  createOpsRoute,
  deleteOpsAircraft,
  deleteOpsAirport,
  deleteOpsFlight,
  deleteOpsFlightInstance,
  deleteOpsRoute,
  getOpsBaseOverview,
  listOpsAircraft,
  listOpsAirports,
  listOpsFlightInstances,
  listOpsFlights,
  listOpsRoutes,
  updateOpsAircraft,
  updateOpsAirport,
  updateOpsFlight,
  updateOpsFlightInstance,
  updateOpsRoute
} from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const saving = ref(false)
const activeTab = ref('airports')
const selectedId = ref(null)
const overview = reactive({ stats: {} })
const filters = reactive({
  airports: { q: '' },
  routes: { q: '' },
  aircraft: { q: '' },
  flights: { q: '' },
  instances: { q: '' }
})
const buckets = reactive({
  airports: [],
  routes: [],
  aircraft: [],
  flights: [],
  instances: []
})

const draftAirport = reactive(emptyAirport())
const draftRoute = reactive(emptyRoute())
const draftAircraft = reactive(emptyAircraft())
const draftFlight = reactive(emptyFlight())
const draftInstance = reactive(emptyInstance())

const tabItems = [
  { key: 'airports', label: '机场', desc: '前台 landing / 搜索表单 / 文案展示' },
  { key: 'routes', label: '航线', desc: '方向性倍率、税费、距离' },
  { key: 'aircraft', label: '机型', desc: '供座位模板与航班模板复用' },
  { key: 'flights', label: '航班模板', desc: '班期、时刻、航线、机型' },
  { key: 'instances', label: '每日实例', desc: '搜索 / Hold / Journey 的实际承载对象' }
]

const activeMeta = computed(() => ({
  airports: { label: '机场', description: '维护 IATA、城市、机场名称与时区。', searchPlaceholder: '按 IATA / 城市 / 名称查找' },
  routes: { label: '航线', description: '方向性航线决定去程/返程差异与基本定价参数。', searchPlaceholder: '按机场代码 / 城市筛选' },
  aircraft: { label: '机型', description: '维护机型主数据，座位模板与航班模板都引用它。', searchPlaceholder: '按机型编码 / 制造商筛选' },
  flights: { label: '航班模板', description: '定义可运营的航班计划模板。', searchPlaceholder: '按航班号 / 航线 / 机型筛选' },
  instances: { label: '每日实例', description: '每日实例是库存、报价、Journey 的真实承载对象。', searchPlaceholder: '按航班号 / 航线筛选' }
}[activeTab.value]))

const activeItems = computed(() => ({
  airports: buckets.airports,
  routes: buckets.routes,
  aircraft: buckets.aircraft,
  flights: buckets.flights,
  instances: buckets.instances
}[activeTab.value] || []))

const validationMessage = computed(() => getValidationMessage())
const canSave = computed(() => !validationMessage.value)

function emptyAirport() {
  return { iata_code: '', name: '', city: '', country: '', timezone: '' }
}
function emptyRoute() {
  return {
    origin: null,
    destination: null,
    distance_km: null,
    active: true,
    base_fare_per_km: '0.480',
    market_multiplier: '1.000',
    weekend_multiplier: '1.060',
    directional_bias_multiplier: '1.000',
    base_airport_fee: '50.00',
    fuel_surcharge: '40.00'
  }
}
function emptyAircraft() {
  return { code: '', manufacturer: '', model: '', seat_capacity: null }
}
function emptyFlight() {
  return {
    airline_code: 'OA',
    flight_no: '',
    route: null,
    aircraft: null,
    scheduled_departure_time: '08:00',
    scheduled_arrival_time: '10:00',
    days_of_week: '1111111',
    active: true
  }
}
function emptyInstance() {
  return { flight: null, departure_date: '', status: 'SCHEDULED' }
}

function resetObject(target, source) {
  Object.keys(target).forEach((key) => delete target[key])
  Object.assign(target, source)
}

function hydrateDraft(item) {
  if (activeTab.value === 'airports') {
    resetObject(draftAirport, { ...emptyAirport(), ...item })
  } else if (activeTab.value === 'routes') {
    resetObject(draftRoute, { ...emptyRoute(), ...item })
  } else if (activeTab.value === 'aircraft') {
    resetObject(draftAircraft, { ...emptyAircraft(), ...item })
  } else if (activeTab.value === 'flights') {
    resetObject(draftFlight, { ...emptyFlight(), ...item })
  } else {
    resetObject(draftInstance, { ...emptyInstance(), ...item })
  }
}

function selectItem(item) {
  selectedId.value = item.id
  hydrateDraft(item)
}

function startCreate() {
  selectedId.value = null
  resetDraft()
}

function resetDraft() {
  if (activeTab.value === 'airports') resetObject(draftAirport, emptyAirport())
  if (activeTab.value === 'routes') resetObject(draftRoute, emptyRoute())
  if (activeTab.value === 'aircraft') resetObject(draftAircraft, emptyAircraft())
  if (activeTab.value === 'flights') resetObject(draftFlight, emptyFlight())
  if (activeTab.value === 'instances') resetObject(draftInstance, emptyInstance())
}

function getValidationMessage() {
  if (activeTab.value === 'airports') {
    if (!String(draftAirport.iata_code || '').trim()) return '请先填写 3 位机场 IATA Code。'
    if (String(draftAirport.iata_code || '').trim().length !== 3) return '机场 IATA Code 需为 3 位字母。'
    if (!String(draftAirport.name || '').trim()) return '请填写机场名称后再保存。'
    return ''
  }

  if (activeTab.value === 'routes') {
    if (!draftRoute.origin || !draftRoute.destination) return '请先选择出发机场和到达机场。'
    if (Number(draftRoute.origin) === Number(draftRoute.destination)) return '出发机场和到达机场不能相同。'
    return ''
  }

  if (activeTab.value === 'aircraft') {
    if (!String(draftAircraft.code || '').trim()) return '请填写机型编码后再保存。'
    return ''
  }

  if (activeTab.value === 'flights') {
    if (!String(draftFlight.airline_code || '').trim()) return '请填写航司代码。'
    if (!String(draftFlight.flight_no || '').trim()) return '请填写航班号。'
    if (!draftFlight.route) return '请先选择航线。'
    if (!draftFlight.aircraft) return '请先选择机型。'
    if (!/^[01]{7}$/.test(String(draftFlight.days_of_week || '').trim())) return '运行掩码需为 7 位 0/1 字符串。'
    return ''
  }

  if (!draftInstance.flight) return '请先选择航班模板。'
  if (!String(draftInstance.departure_date || '').trim()) return '请先填写出发日期。'
  return ''
}

async function loadAll() {
  try {
    const [baseOverview, airports, routes, aircraft, flights, instances] = await Promise.all([
      getOpsBaseOverview(),
      listOpsAirports(),
      listOpsRoutes(),
      listOpsAircraft(),
      listOpsFlights(),
      listOpsFlightInstances()
    ])
    Object.assign(overview, baseOverview)
    buckets.airports = airports || []
    buckets.routes = routes || []
    buckets.aircraft = aircraft || []
    buckets.flights = flights || []
    buckets.instances = instances || []
  } catch (error) {
    notices.error('基础数据加载失败', error.message)
  }
}

async function reloadActiveTab() {
  try {
    if (activeTab.value === 'airports') buckets.airports = await listOpsAirports(filters.airports)
    if (activeTab.value === 'routes') buckets.routes = await listOpsRoutes(filters.routes)
    if (activeTab.value === 'aircraft') buckets.aircraft = await listOpsAircraft(filters.aircraft)
    if (activeTab.value === 'flights') buckets.flights = await listOpsFlights(filters.flights)
    if (activeTab.value === 'instances') buckets.instances = await listOpsFlightInstances(filters.instances)
  } catch (error) {
    notices.error('列表刷新失败', error.message)
  }
}

async function saveCurrent() {
  if (!canSave.value) {
    notices.error('表单未完成', validationMessage.value)
    return
  }
  saving.value = true
  try {
    if (activeTab.value === 'airports') {
      selectedId.value ? await updateOpsAirport(selectedId.value, draftAirport) : await createOpsAirport(draftAirport)
    } else if (activeTab.value === 'routes') {
      selectedId.value ? await updateOpsRoute(selectedId.value, draftRoute) : await createOpsRoute(draftRoute)
    } else if (activeTab.value === 'aircraft') {
      selectedId.value ? await updateOpsAircraft(selectedId.value, draftAircraft) : await createOpsAircraft(draftAircraft)
    } else if (activeTab.value === 'flights') {
      selectedId.value ? await updateOpsFlight(selectedId.value, draftFlight) : await createOpsFlight(draftFlight)
    } else {
      selectedId.value ? await updateOpsFlightInstance(selectedId.value, draftInstance) : await createOpsFlightInstance(draftInstance)
    }
    notices.success(`${activeMeta.value.label}${selectedId.value ? '已更新' : '已创建'}`)
    await loadAll()
    startCreate()
  } catch (error) {
    notices.error('保存失败', error.message)
  } finally {
    saving.value = false
  }
}

async function removeCurrent() {
  if (!selectedId.value) return
  if (!window.confirm(`确认删除当前${activeMeta.value.label}吗？`)) return
  const id = selectedId.value
  try {
    if (activeTab.value === 'airports') await deleteOpsAirport(id)
    else if (activeTab.value === 'routes') await deleteOpsRoute(id)
    else if (activeTab.value === 'aircraft') await deleteOpsAircraft(id)
    else if (activeTab.value === 'flights') await deleteOpsFlight(id)
    else await deleteOpsFlightInstance(id)
    notices.success(`${activeMeta.value.label}已删除`)
    await loadAll()
    startCreate()
  } catch (error) {
    notices.error('删除失败', error.message)
  }
}


watch(activeTab, () => {
  startCreate()
})

onMounted(loadAll)
</script>
