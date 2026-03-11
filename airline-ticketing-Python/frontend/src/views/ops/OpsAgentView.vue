<template>
  <section class="page-section no-padding-top ops-page stack-column">
    <div class="section-header">
      <div>
        <p class="eyebrow">Agent 运营</p>
        <h1>会话、Runs、工具目录与待确认动作</h1>
        <p>这页不再只是摘要卡片，而是可真正查看 session / run 细节。它和客户端 Assistant 页面共享同一套后端 Agent 能力，因此能直接排查 planner、tool arguments、result payload 与待确认状态。</p>
      </div>
      <div class="button-row">
        <button class="button button-secondary" @click="loadAll">刷新全部</button>
        <button class="button button-primary" @click="activeTab = 'runs'">查看最新 Runs</button>
      </div>
    </div>

    <div class="ops-stat-grid">
      <OpsStatCard title="工具数" :value="overview.stats?.tool_count || 0" subtitle="Tool catalog" />
      <OpsStatCard title="会话数" :value="overview.stats?.session_count || 0" subtitle="Agent sessions" />
      <OpsStatCard title="运行次数" :value="overview.stats?.run_count || 0" subtitle="Agent runs" />
      <OpsStatCard title="待确认" :value="overview.stats?.pending_confirmation_count || 0" subtitle="Pending confirmation runs" />
    </div>

    <div class="card-surface stack-column">
      <OpsTabNav v-model="activeTab" :items="tabItems" />

      <form v-if="activeTab !== 'tools'" class="inline-form" @submit.prevent="reloadActiveTab">
        <label class="field-label compact grow">
          <span>关键字</span>
          <input v-model="filters[activeTab].keyword" class="field-input" :placeholder="activeTab === 'sessions' ? '标题 / 最近意图 / 工具 / 会员手机号' : '意图 / 工具 / 用户消息 / 会员手机号'" />
        </label>
        <label class="field-label compact">
          <span>状态</span>
          <input v-model="filters[activeTab].status" class="field-input" placeholder="留空表示全部" />
        </label>
        <label v-if="activeTab === 'runs'" class="field-label compact">
          <span>Planner</span>
          <select v-model="filters.runs.planner_mode" class="field-input">
            <option value="">全部</option>
            <option value="HEURISTIC">HEURISTIC</option>
            <option value="EXPLICIT_TOOL">EXPLICIT_TOOL</option>
          </select>
        </label>
        <button class="button button-primary">查询</button>
      </form>
    </div>

    <div v-if="activeTab === 'tools'" class="card-surface stack-column">
      <div class="section-header compact">
        <div>
          <h2>工具目录</h2>
          <p>和后端实际 tool catalog 保持一致，可快速核对哪些动作需要 confirmation。</p>
        </div>
        <span class="status-pill">{{ (overview.tools || []).length }} 个</span>
      </div>
      <div class="mini-list grid-two-column">
        <article v-for="tool in overview.tools || []" :key="tool.name" class="mini-list__item card-surface nested-surface">
          <strong>{{ tool.name }}</strong>
          <span>{{ tool.description }}</span>
          <small>{{ tool.requires_confirmation ? '需确认执行' : '可直接执行' }}</small>
          <small>category: {{ tool.category }}</small>
        </article>
      </div>
    </div>

    <div v-else-if="activeTab === 'sessions'" class="card-surface stack-column">
      <div class="section-header compact">
        <div>
          <h2>Session 列表</h2>
          <p>用于观察客户端 Assistant 是否在稳定地产生可追踪会话。</p>
        </div>
        <span class="status-pill">{{ sessions.length }} 条</span>
      </div>
      <div class="table-shell">
        <table class="ops-table ops-table--interactive">
          <thead>
            <tr><th>Session</th><th>会员</th><th>状态</th><th>最近意图 / 工具</th><th>更新时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in sessions" :key="item.session_id" @click="openSession(item.session_id)">
              <td><strong>{{ item.title || item.session_id }}</strong><br /><small>{{ item.session_id }}</small></td>
              <td>{{ item.member_mobile || '游客' }}</td>
              <td>{{ item.status }}</td>
              <td>{{ item.last_intent || '—' }}<br /><small>{{ item.last_tool_name || '—' }}</small></td>
              <td>{{ item.updated_at }}</td>
            </tr>
            <tr v-if="!sessions.length"><td colspan="5"><EmptyState title="暂无 Session" description="先在客户端 Assistant 中发起一次对话。" /></td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-else class="card-surface stack-column">
      <div class="section-header compact">
        <div>
          <h2>Run 列表</h2>
          <p>直接排查 planner mode、requires confirmation、selected tool 与最终结果。</p>
        </div>
        <span class="status-pill">{{ runs.length }} 条</span>
      </div>
      <div class="table-shell">
        <table class="ops-table ops-table--interactive">
          <thead>
            <tr><th>Run</th><th>Intent / Tool</th><th>Planner</th><th>状态</th><th>摘要</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in runs" :key="item.run_id" @click="openRun(item.run_id)">
              <td><strong>{{ item.run_id }}</strong><br /><small>{{ item.session_id }}</small></td>
              <td>{{ item.intent || '—' }}<br /><small>{{ item.selected_tool || '—' }}</small></td>
              <td>{{ item.planner_mode }}</td>
              <td>{{ item.status }}<br /><small v-if="item.requires_confirmation">需要确认</small></td>
              <td>{{ item.summary || item.user_message || '—' }}</td>
            </tr>
            <tr v-if="!runs.length"><td colspan="5"><EmptyState title="暂无 Run" description="先在客户端 Assistant 页面执行一次任务。" /></td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <OpsDrawer
      v-model="drawerOpen"
      eyebrow="Agent Detail"
      :title="drawerTitle"
      :description="drawerDescription"
    >
      <div v-if="drawerPayload" class="stack-column">
        <div v-if="drawerMode === 'session'" class="stack-column">
          <div class="detail-grid detail-grid--compact">
            <div class="detail-card"><span class="info-label">状态</span><strong>{{ drawerPayload.status }}</strong></div>
            <div class="detail-card"><span class="info-label">会员</span><strong>{{ drawerPayload.member_mobile || '游客' }}</strong></div>
            <div class="detail-card"><span class="info-label">最近意图</span><strong>{{ drawerPayload.last_intent || '—' }}</strong></div>
            <div class="detail-card"><span class="info-label">最近工具</span><strong>{{ drawerPayload.last_tool_name || '—' }}</strong></div>
          </div>
          <div class="helper-card stack-column">
            <h3>Runs</h3>
            <table class="ops-table">
              <thead><tr><th>序号</th><th>Intent / Tool</th><th>状态</th><th>摘要</th></tr></thead>
              <tbody>
                <tr v-for="run in drawerPayload.runs || []" :key="run.run_id">
                  <td>#{{ run.sequence_no }}</td>
                  <td>{{ run.intent || '—' }}<br /><small>{{ run.selected_tool || '—' }}</small></td>
                  <td>{{ run.status }}</td>
                  <td>{{ run.summary || run.user_message || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div v-else class="stack-column">
          <div class="detail-grid detail-grid--compact">
            <div class="detail-card"><span class="info-label">Planner</span><strong>{{ drawerPayload.planner_mode }}</strong></div>
            <div class="detail-card"><span class="info-label">状态</span><strong>{{ drawerPayload.status }}</strong></div>
            <div class="detail-card"><span class="info-label">Intent</span><strong>{{ drawerPayload.intent || '—' }}</strong></div>
            <div class="detail-card"><span class="info-label">Tool</span><strong>{{ drawerPayload.selected_tool || '—' }}</strong></div>
          </div>
          <div class="helper-card stack-column">
            <h3>用户输入</h3>
            <pre>{{ pretty(drawerPayload.user_payload || {}) }}</pre>
          </div>
          <div class="helper-card stack-column">
            <h3>Tool Arguments</h3>
            <pre>{{ pretty(drawerPayload.tool_arguments || {}) }}</pre>
          </div>
          <div class="helper-card stack-column">
            <h3>Result Payload</h3>
            <pre>{{ pretty(drawerPayload.result_payload || {}) }}</pre>
          </div>
          <div class="helper-card stack-column" v-if="(drawerPayload.pending_action_payload && Object.keys(drawerPayload.pending_action_payload).length) || drawerPayload.requires_confirmation">
            <h3>Pending / Confirmation</h3>
            <pre>{{ pretty({ requires_confirmation: drawerPayload.requires_confirmation, confirmed: drawerPayload.confirmed, pending_action_payload: drawerPayload.pending_action_payload || {} }) }}</pre>
          </div>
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
import OpsTabNav from '../../components/ops/OpsTabNav.vue'
import {
  getOpsAgentOverview,
  getOpsAgentRun,
  getOpsAgentSession,
  listOpsAgentRuns,
  listOpsAgentSessions
} from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const activeTab = ref('runs')
const overview = reactive({ stats: {}, tools: [] })
const sessions = ref([])
const runs = ref([])
const drawerOpen = ref(false)
const drawerPayload = ref(null)
const drawerMode = ref('run')
const drawerTitle = ref('Agent Detail')
const drawerDescription = ref('查看 Agent 会话 / 运行详情。')

const filters = reactive({
  sessions: { keyword: '', status: '' },
  runs: { keyword: '', status: '', planner_mode: '' }
})

const tabItems = [
  { key: 'runs', label: 'Runs', desc: '执行轨迹与结果载荷' },
  { key: 'sessions', label: 'Sessions', desc: '会话与上下文连续性' },
  { key: 'tools', label: 'Tools', desc: '能力目录与确认策略' }
]

function pretty(value) {
  return JSON.stringify(value, null, 2)
}

async function loadOverview() {
  Object.assign(overview, await getOpsAgentOverview())
}

async function reloadActiveTab() {
  if (activeTab.value === 'sessions') {
    sessions.value = await listOpsAgentSessions(filters.sessions)
    return
  }
  if (activeTab.value === 'runs') {
    runs.value = await listOpsAgentRuns(filters.runs)
  }
}

async function loadAll() {
  try {
    await Promise.all([
      loadOverview(),
      listOpsAgentSessions(filters.sessions).then((payload) => { sessions.value = payload }),
      listOpsAgentRuns(filters.runs).then((payload) => { runs.value = payload })
    ])
  } catch (error) {
    notices.error('Agent 运营数据加载失败', error.message)
  }
}

async function openSession(sessionId) {
  try {
    drawerPayload.value = await getOpsAgentSession(sessionId)
    drawerMode.value = 'session'
    drawerTitle.value = drawerPayload.value.title || drawerPayload.value.session_id
    drawerDescription.value = 'Session 明细与下属 runs。'
    drawerOpen.value = true
  } catch (error) {
    notices.error('Session 详情加载失败', error.message)
  }
}

async function openRun(runId) {
  try {
    drawerPayload.value = await getOpsAgentRun(runId)
    drawerMode.value = 'run'
    drawerTitle.value = drawerPayload.value.run_id
    drawerDescription.value = 'Run 输入、工具参数与结果载荷。'
    drawerOpen.value = true
  } catch (error) {
    notices.error('Run 详情加载失败', error.message)
  }
}

onMounted(loadAll)
</script>
