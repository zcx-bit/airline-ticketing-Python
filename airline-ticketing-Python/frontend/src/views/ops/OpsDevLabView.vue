<template>
  <section class="page-section no-padding-top ops-page stack-column">
    <div class="section-header">
      <div>
        <p class="eyebrow">系统诊断</p>
        <h1>接口探针与系统入口</h1>
        <p>汇总关键 API、管理入口与运行诊断链接，便于排障、巡检与联通核验。</p>
      </div>
      <button class="button button-secondary" @click="loadData">刷新</button>
    </div>

    <div class="stack-column">
      <div v-for="panel in lab.panels || []" :key="panel.title" class="card-surface">
        <div class="section-header compact"><div><h2>{{ panel.title }}</h2></div></div>
        <div class="ops-shortcuts">
          <a v-for="item in panel.items || []" :key="item.href" class="route-card ops-shortcut" :href="item.href" target="_blank" rel="noreferrer">
            <strong>{{ item.label }}</strong>
            <span>{{ item.href }}</span>
          </a>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive } from 'vue'
import { getOpsDevLab } from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const lab = reactive({})

async function loadData() {
  try {
    Object.assign(lab, await getOpsDevLab())
  } catch (error) {
    notices.error('系统诊断加载失败', error.message)
  }
}

onMounted(loadData)
</script>
