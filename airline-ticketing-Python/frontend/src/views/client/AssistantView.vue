<template>
  <section class="page-section assistant-workspace">
    <aside class="card-surface assistant-sidebar stack-column">
      <div class="section-header compact">
        <div>
          <p class="eyebrow">AI Agent</p>
          <h2>会话列表</h2>
        </div>
        <button class="button button-primary button-small" @click="createSession">新建会话</button>
      </div>
      <div class="mini-list assistant-session-list">
        <button v-for="session in sessions" :key="session.session_id" class="route-card ops-shortcut" :class="{ 'is-selected': activeSessionId === session.session_id }" @click="selectSession(session.session_id)">
          <strong>{{ session.title || session.session_id }}</strong>
          <span>{{ session.status }}</span>
          <small>{{ session.last_tool_name || session.last_intent || '等待新的任务' }}</small>
        </button>
      </div>
      <div class="helper-card stack-column">
        <strong>当前可执行工具</strong>
        <div class="mini-list compact-mini-list">
          <article v-for="tool in tools" :key="tool.name" class="mini-list__item">
            <strong>{{ tool.name }}</strong>
            <small>{{ tool.requires_confirmation ? '需确认后执行' : '可直接执行' }}</small>
          </article>
        </div>
      </div>
    </aside>

    <div class="card-surface assistant-main stack-column">
      <div class="section-header compact">
        <div>
          <p class="eyebrow">Conversation</p>
          <h1>{{ activeSession?.title || '智能助手' }}</h1>
          <p>通过统一的 Agent 工作流调度搜索、报价、下单、退改签与出行服务能力。</p>
        </div>
        <div class="button-row">
          <button class="button button-secondary button-small" @click="refreshSessions">刷新会话</button>
          <button class="button button-secondary button-small" :disabled="running || !activeSessionId" @click="runExplicitTool">显式调用 Pricing Preview</button>
        </div>
      </div>

      <div class="assistant-thread">
        <article v-for="run in runs" :key="run.run_id" class="assistant-bubble-set">
          <div class="assistant-bubble assistant-bubble--user">
            <small>用户任务</small>
            <strong>{{ run.user_message || run.intent || '显式工具调用' }}</strong>
          </div>
          <div class="assistant-bubble assistant-bubble--agent">
            <div class="section-header compact">
              <div>
                <strong>{{ run.summary || run.intent || 'Agent Run' }}</strong>
                <p>Tool：{{ run.selected_tool || 'Auto Plan' }} · 模式：{{ run.planner_mode }}</p>
              </div>
              <span class="status-pill">{{ run.status }}</span>
            </div>
            <pre v-if="run.result_payload && Object.keys(run.result_payload).length">{{ pretty(run.result_payload) }}</pre>
            <pre v-else-if="run.pending_action_payload && Object.keys(run.pending_action_payload).length">{{ pretty(run.pending_action_payload) }}</pre>
            <div v-if="run.requires_confirmation && !run.confirmed && run.status === 'PENDING_CONFIRMATION'" class="button-row">
              <button class="button button-primary button-small" @click="confirmRun(run, true)">确认执行</button>
              <button class="button button-secondary button-small" @click="confirmRun(run, false)">取消</button>
            </div>
          </div>
        </article>
        <div v-if="!runs.length" class="empty-state compact-empty">
          <strong>还没有对话</strong>
          <p>你可以直接描述任务（例如查询某日航班并获取报价），也可以在左侧选择工具进行显式调用。</p>
        </div>
      </div>

      <div class="assistant-composer">
        <label class="field-label">
          <span>输入你的任务</span>
          <textarea v-model="prompt" class="field-input" rows="4" placeholder="例如：帮我找明天从 SFO 飞 LAX 的经济舱，给出价格并尝试锁定库存。"></textarea>
        </label>
        <div class="button-row button-row--stretch">
          <button class="button button-primary" :disabled="running || !activeSessionId || !prompt.trim()" @click="runPrompt">{{ running ? '执行中...' : '发送给 Agent' }}</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { confirmAgentRun, createAgentSession, getAgentSession, listAgentSessions, listAgentTools, runAgent } from '../../api/agent'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const sessions = ref([])
const tools = ref([])
const activeSession = ref(null)
const prompt = ref('')
const running = ref(false)

const activeSessionId = computed(() => activeSession.value?.session_id || '')
const runs = computed(() => activeSession.value?.runs || [])

function pretty(value) {
  return JSON.stringify(value, null, 2)
}

async function refreshSessions() {
  try {
    sessions.value = await listAgentSessions()
    if (!activeSessionId.value && sessions.value.length) {
      await selectSession(sessions.value[0].session_id)
    }
  } catch (error) {
    notices.error('会话列表加载失败', error.message)
  }
}

async function refreshTools() {
  try {
    tools.value = await listAgentTools()
  } catch (error) {
    notices.error('工具目录加载失败', error.message)
  }
}

async function createSession() {
  try {
    const session = await createAgentSession({ title: `客户端助手 ${new Date().toLocaleTimeString()}` })
    await refreshSessions()
    await selectSession(session.session_id)
    notices.success('已创建新会话')
  } catch (error) {
    notices.error('创建会话失败', error.message)
  }
}

async function selectSession(sessionId) {
  try {
    activeSession.value = await getAgentSession(sessionId)
  } catch (error) {
    notices.error('会话详情加载失败', error.message)
  }
}

async function runPrompt() {
  if (!activeSessionId.value || !prompt.value.trim()) return
  running.value = true
  try {
    await runAgent(activeSessionId.value, { message: prompt.value.trim() })
    prompt.value = ''
    await selectSession(activeSessionId.value)
  } catch (error) {
    notices.error('Agent 执行失败', error.message)
  } finally {
    running.value = false
  }
}

async function runExplicitTool() {
  if (!activeSessionId.value) return
  running.value = true
  try {
    await runAgent(activeSessionId.value, {
      tool_name: 'pricing_preview',
      tool_args: {
        origin: 'SFO',
        destination: 'LAX',
        departure_date: new Date().toISOString().slice(0, 10),
        adult_count: 1,
        child_count: 0,
        infant_count: 0,
        cabin_class: 'ECONOMY',
        checked_baggage_pieces: 0,
        include_seat_selection: false
      }
    })
    await selectSession(activeSessionId.value)
  } catch (error) {
    notices.error('显式工具调用失败', error.message)
  } finally {
    running.value = false
  }
}

async function confirmRun(run, confirmed) {
  try {
    await confirmAgentRun(activeSessionId.value, run.run_id, confirmed)
    await selectSession(activeSessionId.value)
    notices.success(confirmed ? '已确认执行' : '已取消待确认动作')
  } catch (error) {
    notices.error('确认失败', error.message)
  }
}

onMounted(async () => {
  await Promise.all([refreshSessions(), refreshTools()])
  if (!sessions.value.length) {
    await createSession()
  }
})
</script>
