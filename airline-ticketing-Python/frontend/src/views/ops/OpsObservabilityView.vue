<template>
  <section class="page-section no-padding-top ops-page stack-column">
    <div class="section-header">
      <div>
        <p class="eyebrow">监控运维</p>
        <h1>Prometheus / Grafana / Locust 入口与业务快照</h1>
        <p>把 Milestone 9 的监控栈真正收进后台导航，而不是停留在 README 或命令行里。</p>
      </div>
      <button class="button button-secondary" @click="loadData">刷新</button>
    </div>

    <div class="two-column-layout ops-two-column">
      <div class="card-surface">
        <div class="section-header compact"><div><h2>监控入口</h2><p>直接跳转到可观测性链路上的关键页面。</p></div></div>
        <div class="ops-shortcuts">
          <a v-for="item in overview.links || []" :key="item.href" class="route-card ops-shortcut" :href="item.href" target="_blank" rel="noreferrer">
            <strong>{{ item.title }}</strong>
            <span>{{ item.description }}</span>
          </a>
        </div>
      </div>
      <div class="card-surface">
        <div class="section-header compact"><div><h2>运行时快照</h2><p>用于确认当前部署环境、hold backend、metrics path 等关键配置。</p></div></div>
        <pre class="nested-card">{{ pretty(overview.runtime_metrics || {}) }}</pre>
      </div>
    </div>

    <div class="card-surface">
      <div class="section-header compact"><div><h2>业务侧状态快照</h2><p>不代替完整 Grafana，但足够让运营页快速判断链路是否健康。</p></div></div>
      <pre class="nested-card">{{ pretty(overview.business_snapshot || {}) }}</pre>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import { getOpsObservabilityOverview } from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const overview = reactive({})

function pretty(value) {
  return JSON.stringify(value, null, 2)
}

async function loadData() {
  try {
    Object.assign(overview, await getOpsObservabilityOverview())
  } catch (error) {
    notices.error('监控概览加载失败', error.message)
  }
}

onMounted(loadData)
</script>
