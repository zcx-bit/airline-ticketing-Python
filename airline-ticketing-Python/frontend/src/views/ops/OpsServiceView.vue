<template>
  <section class="page-section no-padding-top ops-page stack-column">
    <div class="section-header">
      <div>
        <p class="eyebrow">服务保障 / 票规中台</p>
        <h1>票规档案、退改签服务单与售后审计</h1>
        <p>这轮已经把“只读概览”推进成真正能维护票规、查看服务单详情的后台页面。客户端的退改签能力和这里的规则、服务单记录直接联动。</p>
      </div>
      <div class="button-row">
        <button class="button button-secondary" @click="loadAll">刷新全部</button>
        <button class="button button-primary" @click="activeTab = 'rules'; startCreateRule()">新建票规</button>
      </div>
    </div>

    <div class="ops-stat-grid">
      <OpsStatCard title="票规档案" :value="overview.stats?.fare_rule_profile_count || 0" subtitle="FareRuleProfile" />
      <OpsStatCard title="启用票规" :value="overview.stats?.active_profile_count || 0" subtitle="Active profiles" />
      <OpsStatCard title="服务记录" :value="overview.stats?.service_record_count || 0" subtitle="Refund / Change" />
      <OpsStatCard title="退票单" :value="overview.stats?.refund_count || 0" subtitle="Refund services" />
      <OpsStatCard title="改签单" :value="overview.stats?.change_count || 0" subtitle="Exchange services" />
    </div>

    <div class="card-surface stack-column">
      <OpsTabNav v-model="activeTab" :items="tabItems" />

      <template v-if="activeTab === 'rules'">
        <div class="two-column-layout ops-three-column">
          <div class="card-surface stack-column nested-surface">
            <div class="section-header compact">
              <div>
                <h2>票规列表</h2>
                <p>支持按舱位、启用状态快速过滤。Route = GLOBAL 表示该舱位的默认规则。</p>
              </div>
              <span class="status-pill">{{ fareRules.length }} 条</span>
            </div>
            <form class="inline-form" @submit.prevent="loadFareRules">
              <label class="field-label compact grow"><span>关键字</span><input v-model="ruleFilters.q" class="field-input" placeholder="编码 / 名称" /></label>
              <label class="field-label compact"><span>舱位</span><select v-model="ruleFilters.cabin_class" class="field-input"><option value="">全部</option><option v-for="item in meta.cabin_class_options || []" :key="item.value" :value="item.value">{{ item.label }}</option></select></label>
              <label class="field-label compact"><span>启用</span><select v-model="ruleFilters.active" class="field-input"><option value="">全部</option><option value="true">启用</option><option value="false">停用</option></select></label>
              <button class="button button-primary">查询</button>
            </form>

            <div class="table-shell">
              <table class="ops-table ops-table--interactive">
                <thead><tr><th>编码</th><th>适用范围</th><th>退票</th><th>改签</th></tr></thead>
                <tbody>
                  <tr v-for="item in fareRules" :key="item.id" :class="{ 'is-active': selectedRuleId === item.id }" @click="selectRule(item)">
                    <td><strong>{{ item.code }}</strong><br /><small>{{ item.name }}</small></td>
                    <td>{{ item.route_display }}<br /><small>{{ item.cabin_class }}</small></td>
                    <td>{{ item.refund_allowed ? '允许' : '不允许' }}</td>
                    <td>{{ item.change_allowed ? '允许' : '不允许' }}</td>
                  </tr>
                  <tr v-if="!fareRules.length"><td colspan="4"><EmptyState title="暂无票规" description="可在右侧创建一条新票规。" /></td></tr>
                </tbody>
              </table>
            </div>
          </div>

          <div class="card-surface stack-column nested-surface">
            <div class="section-header compact">
              <div>
                <h2>{{ selectedRuleId ? '编辑票规' : '新建票规' }}</h2>
                <p>先维护核心规则：退票是否允许、手续费模式、改签是否允许、是否限同舱。</p>
              </div>
              <div class="button-row">
                <button class="button button-secondary button-small" @click="resetRuleDraft">重置</button>
                <button v-if="selectedRuleId" class="button button-secondary button-small danger-link" @click="removeRule">删除</button>
              </div>
            </div>

            <div class="stack-column">
              <div class="two-col-grid">
                <label class="field-label"><span>编码</span><input v-model="ruleDraft.code" class="field-input" placeholder="ECO-FLEX" /></label>
                <label class="field-label"><span>名称</span><input v-model="ruleDraft.name" class="field-input" placeholder="经济舱灵活票" /></label>
              </div>
              <div class="three-col-grid">
                <label class="field-label"><span>适用航线</span><select v-model="ruleDraft.route" class="field-input"><option :value="null">GLOBAL</option><option v-for="item in meta.route_options || []" :key="item.id" :value="item.id">{{ item.label }}</option></select></label>
                <label class="field-label"><span>舱位</span><select v-model="ruleDraft.cabin_class" class="field-input"><option v-for="item in meta.cabin_class_options || []" :key="item.value" :value="item.value">{{ item.label }}</option></select></label>
                <label class="field-label"><span>优先级</span><input v-model.number="ruleDraft.priority" type="number" min="1" class="field-input" /></label>
              </div>
              <div class="three-col-grid">
                <label class="field-label"><span>启用</span><select v-model="ruleDraft.active" class="field-input"><option :value="true">启用</option><option :value="false">停用</option></select></label>
                <label class="field-label"><span>币种</span><input v-model="ruleDraft.currency" class="field-input" /></label>
                <label class="field-label"><span>同舱限制</span><select v-model="ruleDraft.allow_same_cabin_only" class="field-input"><option :value="false">不限</option><option :value="true">仅限同舱</option></select></label>
              </div>
            </div>

            <div class="helper-card stack-column">
              <h3>退票规则</h3>
              <div class="three-col-grid">
                <label class="field-label"><span>允许退票</span><select v-model="ruleDraft.refund_allowed" class="field-input"><option :value="true">允许</option><option :value="false">不允许</option></select></label>
                <label class="field-label"><span>可退附加服务</span><select v-model="ruleDraft.ancillary_refundable" class="field-input"><option :value="true">可退</option><option :value="false">不可退</option></select></label>
                <label class="field-label"><span>手续费模式</span><select v-model="ruleDraft.refund_fee_mode" class="field-input"><option v-for="item in meta.fee_mode_options || []" :key="item.value" :value="item.value">{{ item.label }}</option></select></label>
              </div>
              <div class="two-col-grid">
                <label class="field-label"><span>48h 前费率</span><input v-model="ruleDraft.refund_fee_rate_before_48h" class="field-input" /></label>
                <label class="field-label"><span>48h 内费率</span><input v-model="ruleDraft.refund_fee_rate_within_48h" class="field-input" /></label>
              </div>
              <div class="two-col-grid">
                <label class="field-label"><span>48h 前固定费</span><input v-model="ruleDraft.refund_flat_fee_before_48h" class="field-input" /></label>
                <label class="field-label"><span>48h 内固定费</span><input v-model="ruleDraft.refund_flat_fee_within_48h" class="field-input" /></label>
              </div>
            </div>

            <div class="helper-card stack-column">
              <h3>改签规则</h3>
              <div class="three-col-grid">
                <label class="field-label"><span>允许改签</span><select v-model="ruleDraft.change_allowed" class="field-input"><option :value="true">允许</option><option :value="false">不允许</option></select></label>
                <label class="field-label"><span>手续费模式</span><select v-model="ruleDraft.change_fee_mode" class="field-input"><option v-for="item in meta.fee_mode_options || []" :key="item.value" :value="item.value">{{ item.label }}</option></select></label>
                <label class="field-label"><span>No-show 允许改签</span><select v-model="ruleDraft.no_show_change_allowed" class="field-input"><option :value="true">允许</option><option :value="false">不允许</option></select></label>
              </div>
              <div class="two-col-grid">
                <label class="field-label"><span>24h 前改签费</span><input v-model="ruleDraft.change_fee_before_24h" class="field-input" /></label>
                <label class="field-label"><span>24h 内改签费</span><input v-model="ruleDraft.change_fee_within_24h" class="field-input" /></label>
              </div>
              <div class="two-col-grid">
                <label class="field-label"><span>24h 前改签费率</span><input v-model="ruleDraft.change_fee_rate_before_24h" class="field-input" /></label>
                <label class="field-label"><span>24h 内改签费率</span><input v-model="ruleDraft.change_fee_rate_within_24h" class="field-input" /></label>
              </div>
            </div>

            <label class="field-label"><span>备注</span><textarea v-model="ruleDraft.notes" rows="4" class="field-input" placeholder="面向运营的附加说明"></textarea></label>
            <div class="button-row">
              <button class="button button-primary" @click="saveRule" :disabled="savingRule || !canSaveRule">{{ savingRule ? '保存中...' : (selectedRuleId ? '保存票规' : '创建票规') }}</button>
              <button class="button button-secondary" @click="loadFareRules">刷新列表</button>
            </div>
            <p v-if="ruleValidationMessage" class="subtle">{{ ruleValidationMessage }}</p>
          </div>
        </div>
      </template>

      <template v-else>
        <div class="card-surface nested-surface stack-column">
          <form class="inline-form" @submit.prevent="loadServiceRecords">
            <label class="field-label compact grow"><span>关键字</span><input v-model="recordFilters.keyword" class="field-input" placeholder="服务单号 / 原订单 / 新订单" /></label>
            <label class="field-label compact"><span>类型</span><select v-model="recordFilters.service_type" class="field-input"><option value="">全部</option><option value="REFUND">退票</option><option value="CHANGE">改签</option></select></label>
            <label class="field-label compact"><span>状态</span><select v-model="recordFilters.status" class="field-input"><option value="">全部</option><option value="COMPLETED">COMPLETED</option><option value="REJECTED">REJECTED</option></select></label>
            <button class="button button-primary">查询</button>
          </form>

          <div class="table-shell">
            <table class="ops-table ops-table--interactive">
              <thead><tr><th>服务单号</th><th>类型</th><th>订单关系</th><th>金额</th><th>状态</th></tr></thead>
              <tbody>
                <tr v-for="item in serviceRecords" :key="item.service_no" @click="openServiceRecord(item)">
                  <td><strong>{{ item.service_no }}</strong><br /><small>{{ item.created_at }}</small></td>
                  <td>{{ item.service_type_display }}</td>
                  <td>{{ item.order_no }}<br /><small>{{ item.target_order_no || '—' }}</small></td>
                  <td>{{ item.currency }} {{ item.refund_amount || item.additional_collection_amount || 0 }}</td>
                  <td>{{ item.status_display }}</td>
                </tr>
                <tr v-if="!serviceRecords.length"><td colspan="5"><EmptyState title="暂无服务单" description="前台发起退票/改签后，这里会出现服务记录。" /></td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>
    </div>

    <OpsDrawer v-model="serviceDrawerOpen" eyebrow="Service Record" :title="serviceDetail?.service?.service_no || '服务单详情'" description="查看报价载荷、请求载荷、结果载荷以及原单 / 新单关系。">
      <div v-if="serviceDetail" class="stack-column">
        <div class="detail-grid detail-grid--compact">
          <div class="detail-card"><span class="info-label">类型</span><strong>{{ serviceDetail.service.service_type_display }}</strong></div>
          <div class="detail-card"><span class="info-label">状态</span><strong>{{ serviceDetail.service.status_display }}</strong></div>
          <div class="detail-card"><span class="info-label">原订单</span><strong>{{ serviceDetail.order?.order_no || '—' }}</strong></div>
          <div class="detail-card"><span class="info-label">新订单</span><strong>{{ serviceDetail.target_order?.order_no || '—' }}</strong></div>
        </div>
        <div class="helper-card"><strong>金额</strong><p class="subtle">手续费 {{ serviceDetail.service.fee_amount }} / 补收 {{ serviceDetail.service.additional_collection_amount }} / 退款 {{ serviceDetail.service.refund_amount }}</p></div>
        <div class="stack-column">
          <h3>Quote Payload</h3>
          <pre>{{ pretty(serviceDetail.service.quote_payload) }}</pre>
          <h3>Request Payload</h3>
          <pre>{{ pretty(serviceDetail.service.request_payload) }}</pre>
          <h3>Result Payload</h3>
          <pre>{{ pretty(serviceDetail.service.result_payload) }}</pre>
        </div>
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
import {
  createOpsFareRule,
  deleteOpsFareRule,
  getOpsServiceMeta,
  getOpsServiceOverview,
  getOpsServiceRecord,
  listOpsFareRules,
  listOpsServiceRecords,
  updateOpsFareRule
} from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const activeTab = ref('rules')
const overview = reactive({ stats: {} })
const meta = reactive({ cabin_class_options: [], fee_mode_options: [], route_options: [] })
const ruleFilters = reactive({ q: '', cabin_class: '', active: '' })
const recordFilters = reactive({ keyword: '', service_type: '', status: '' })
const fareRules = ref([])
const serviceRecords = ref([])
const selectedRuleId = ref(null)
const savingRule = ref(false)
const serviceDrawerOpen = ref(false)
const serviceDetail = ref(null)
const ruleValidationMessage = computed(() => {
  if (!String(ruleDraft.code || '').trim()) return '请先填写票规编码。'
  if (!String(ruleDraft.name || '').trim()) return '请先填写票规名称。'
  if (!String(ruleDraft.cabin_class || '').trim()) return '请选择适用舱位。'
  return ''
})
const canSaveRule = computed(() => !ruleValidationMessage.value)

const tabItems = [
  { key: 'rules', label: '票规管理', desc: 'CRUD + 规则编辑' },
  { key: 'records', label: '服务单审计', desc: '退票 / 改签记录详情' }
]

const ruleDraft = reactive(emptyRule())

function emptyRule() {
  return {
    code: '',
    name: '',
    route: null,
    cabin_class: 'ECONOMY',
    active: true,
    priority: 100,
    currency: 'CNY',
    refund_allowed: true,
    ancillary_refundable: false,
    refund_fee_mode: 'PERCENTAGE',
    refund_fee_rate_before_48h: '0.1500',
    refund_fee_rate_within_48h: '0.3000',
    refund_flat_fee_before_48h: '0.00',
    refund_flat_fee_within_48h: '0.00',
    change_allowed: true,
    allow_same_cabin_only: false,
    change_fee_mode: 'FLAT',
    change_fee_before_24h: '120.00',
    change_fee_within_24h: '220.00',
    change_fee_rate_before_24h: '0.0000',
    change_fee_rate_within_24h: '0.0000',
    no_show_refund_allowed: false,
    no_show_change_allowed: false,
    no_show_refund_fee_rate: '1.0000',
    no_show_change_fee: '500.00',
    notes: ''
  }
}

function assignRuleDraft(payload) {
  Object.keys(ruleDraft).forEach((key) => { ruleDraft[key] = emptyRule()[key] })
  Object.assign(ruleDraft, payload)
}

function startCreateRule() {
  selectedRuleId.value = null
  assignRuleDraft(emptyRule())
}

function resetRuleDraft() {
  if (!selectedRuleId.value) {
    assignRuleDraft(emptyRule())
    return
  }
  const current = fareRules.value.find((item) => item.id === selectedRuleId.value)
  assignRuleDraft(current || emptyRule())
}

function selectRule(item) {
  selectedRuleId.value = item.id
  assignRuleDraft(item)
}

function pretty(value) {
  return JSON.stringify(value, null, 2)
}

async function loadOverview() {
  Object.assign(overview, await getOpsServiceOverview())
}

async function loadMeta() {
  Object.assign(meta, await getOpsServiceMeta())
}

async function loadFareRules() {
  fareRules.value = await listOpsFareRules(ruleFilters)
}

async function loadServiceRecords() {
  const payload = await listOpsServiceRecords(recordFilters)
  serviceRecords.value = payload.items || []
}

async function loadAll() {
  try {
    await Promise.all([loadOverview(), loadMeta(), loadFareRules(), loadServiceRecords()])
  } catch (error) {
    notices.error('服务保障数据加载失败', error.message)
  }
}

async function saveRule() {
  if (!canSaveRule.value) {
    notices.error('票规表单未完成', ruleValidationMessage.value)
    return
  }
  savingRule.value = true
  try {
    if (selectedRuleId.value) {
      await updateOpsFareRule(selectedRuleId.value, ruleDraft)
    } else {
      await createOpsFareRule(ruleDraft)
    }
    notices.success(selectedRuleId.value ? '票规已更新' : '票规已创建')
    await Promise.all([loadOverview(), loadFareRules()])
    startCreateRule()
  } catch (error) {
    notices.error('票规保存失败', error.message)
  } finally {
    savingRule.value = false
  }
}

async function removeRule() {
  if (!selectedRuleId.value) return
  if (!window.confirm('确认删除当前票规吗？')) return
  try {
    await deleteOpsFareRule(selectedRuleId.value)
    notices.success('票规已删除')
    await Promise.all([loadOverview(), loadFareRules()])
    startCreateRule()
  } catch (error) {
    notices.error('票规删除失败', error.message)
  }
}

async function openServiceRecord(item) {
  try {
    serviceDetail.value = await getOpsServiceRecord(item.service_no)
    serviceDrawerOpen.value = true
  } catch (error) {
    notices.error('服务单详情加载失败', error.message)
  }
}

onMounted(async () => {
  startCreateRule()
  await loadAll()
})
</script>
