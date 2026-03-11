<template>
  <section class="page-section no-padding-top ops-page stack-column">
    <div class="section-header">
      <div>
        <p class="eyebrow">定价中台</p>
        <h1>模型概览、快速激活与价格预览</h1>
        <p>这页既能看当前 active model，也能对样例航线做 preview，方便验证 V2 动态定价链路。</p>
      </div>
      <div class="button-row">
        <button class="button button-secondary" @click="loadData">刷新</button>
        <button class="button button-primary" :disabled="training" @click="trainModel">{{ training ? '训练中...' : '训练新模型' }}</button>
      </div>
    </div>

    <div class="ops-stat-grid">
      <OpsStatCard title="模型数量" :value="overview.stats?.model_count || 0" subtitle="PricingModelArtifact" />
      <OpsStatCard title="当前活跃模型" :value="overview.stats?.active_model || 'RULE_V1'" subtitle="Offer multiplier" />
      <OpsStatCard title="算法" :value="overview.stats?.active_model_algorithm || 'Rule Engine'" subtitle="Current inference backend" />
      <OpsStatCard title="可预览航线" :value="overview.stats?.route_count || 0" subtitle="Route sample base" />
    </div>

    <div class="two-column-layout ops-two-column">
      <div class="card-surface">
        <div class="section-header compact"><div><h2>模型列表</h2><p>支持直接激活一版模型；保持与后端 V2 训练链路联动。</p></div></div>
        <div class="table-shell">
          <table class="ops-table">
            <thead><tr><th>版本</th><th>算法</th><th>状态</th><th>训练时间</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="item in overview.models || []" :key="item.version">
                <td>{{ item.version }}</td>
                <td>{{ item.algorithm }}</td>
                <td>{{ item.status }} <small v-if="item.is_active">(ACTIVE)</small></td>
                <td>{{ item.trained_at || item.created_at }}</td>
                <td><button class="button button-secondary button-small" :disabled="item.is_active || activating === item.version" @click="activate(item.version)">{{ activating === item.version ? '激活中...' : (item.is_active ? '已激活' : '激活') }}</button></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div class="card-surface">
        <div class="section-header compact"><div><h2>快速价格预览</h2><p>选取样例航线，直接查看当前模型对报价上下文的推断。</p></div></div>
        <div class="mini-list">
          <button v-for="sample in overview.preview_samples || []" :key="sample.label" class="route-card ops-shortcut" @click="runPreview(sample.payload)">
            <strong>{{ sample.label }}</strong>
            <span>点击查看 preview</span>
          </button>
        </div>
        <pre v-if="previewResult" class="nested-card">{{ pretty(previewResult) }}</pre>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import OpsStatCard from '../../components/ops/OpsStatCard.vue'
import { activateOpsPricingModel, getOpsPricingOverview, previewOpsPricing, trainOpsPricingModel } from '../../api/ops'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const overview = reactive({ stats: {} })
const previewResult = ref(null)
const training = ref(false)
const activating = ref('')

function pretty(value) {
  return JSON.stringify(value, null, 2)
}

async function loadData() {
  try {
    Object.assign(overview, await getOpsPricingOverview())
  } catch (error) {
    notices.error('定价概览加载失败', error.message)
  }
}

async function activate(version) {
  activating.value = version
  try {
    await activateOpsPricingModel(version)
    notices.success('模型已激活', version)
    await loadData()
  } catch (error) {
    notices.error('模型激活失败', error.message)
  } finally {
    activating.value = ''
  }
}

async function trainModel() {
  training.value = true
  try {
    await trainOpsPricingModel({ days_ahead: 30, samples_per_instance: 18, activate: true, include_order_history: true, ensure_future_instances: true, random_seed: 42, notes: 'trained from ops console' })
    notices.success('模型训练完成')
    await loadData()
  } catch (error) {
    notices.error('模型训练失败', error.message)
  } finally {
    training.value = false
  }
}

async function runPreview(payload) {
  try {
    previewResult.value = await previewOpsPricing(payload)
  } catch (error) {
    notices.error('价格预览失败', error.message)
  }
}

onMounted(loadData)
</script>
