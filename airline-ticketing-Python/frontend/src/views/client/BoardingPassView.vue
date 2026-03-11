<template>
  <section class="page-section narrow-page">
    <div class="card-surface">
      <div class="section-header">
        <div>
          <h1>登机牌</h1>
          <p>展示电子登机凭证与座位信息；后续可扩展对接航司 DCS / 条码规范与安检通行能力。</p>
        </div>
        <button class="button button-secondary" @click="loadBoardingPasses">刷新</button>
      </div>
      <div v-if="!passes.length" class="empty-state compact-empty">
        <strong>还没有可展示的登机牌</strong>
        <p>请先完成值机。</p>
      </div>
      <div v-else class="boarding-pass-list">
        <article v-for="item in passes" :key="item.boarding_pass_no" class="boarding-pass-card">
          <p class="eyebrow">{{ item.passenger_name }}</p>
          <h3>{{ item.boarding_pass_no }}</h3>
          <p>座位：{{ item.seat_display || '系统待分配' }}</p>
          <pre>{{ pretty(item.boarding_pass_payload) }}</pre>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { listBoardingPasses } from '../../api/journey'
import { useNoticeStore } from '../../stores/notice'
import { useRouteState } from '../../router'

const notices = useNoticeStore()
const routeState = useRouteState()
const passes = ref([])
const pretty = (value) => JSON.stringify(value, null, 2)

async function loadBoardingPasses() {
  try {
    passes.value = await listBoardingPasses(routeState.params.orderNo)
  } catch (error) {
    notices.error('加载登机牌失败', error.message)
  }
}

onMounted(loadBoardingPasses)
</script>
