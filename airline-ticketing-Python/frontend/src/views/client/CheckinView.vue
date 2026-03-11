<template>
  <section class="page-section narrow-page">
    <div class="card-surface">
      <div class="section-header">
        <div>
          <h1>在线值机</h1>
          <p>页面先判断 eligibility，再提交值机。若没有座位，会在后端自动分配一个可用座位。</p>
        </div>
      </div>
      <div class="button-row">
        <button class="button button-secondary" @click="loadEligibility">刷新资格</button>
        <button class="button button-primary" :disabled="!eligibility" @click="submitCheckinAction">提交值机</button>
      </div>
      <div class="card-surface nested-card" v-if="eligibility">
        <h3>值机资格</h3>
        <pre>{{ pretty(eligibility) }}</pre>
      </div>
      <div class="card-surface nested-card" v-if="submitPayload">
        <h3>值机结果</h3>
        <pre>{{ pretty(submitPayload) }}</pre>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { getCheckinEligibility, submitCheckin } from '../../api/journey'
import { useNoticeStore } from '../../stores/notice'
import { useRouteState } from '../../router'

const notices = useNoticeStore()
const routeState = useRouteState()
const eligibility = ref(null)
const submitPayload = ref(null)
const pretty = (value) => JSON.stringify(value, null, 2)

async function loadEligibility() {
  try {
    eligibility.value = await getCheckinEligibility(routeState.params.orderNo, {})
  } catch (error) {
    notices.error('获取值机资格失败', error.message)
  }
}

async function submitCheckinAction() {
  try {
    submitPayload.value = await submitCheckin(routeState.params.orderNo, { channel: 'ONLINE' })
    notices.success('值机成功')
    await loadEligibility()
  } catch (error) {
    notices.error('值机失败', error.message)
  }
}

onMounted(loadEligibility)
</script>
