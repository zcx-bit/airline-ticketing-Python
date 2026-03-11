<template>
  <form class="search-panel" @submit.prevent="submit">
    <div class="search-panel__grid">
      <label>
        出发地
        <select v-model="local.origin">
          <option value="">请选择机场</option>
          <option v-for="airport in airports" :key="airport.iata_code" :value="airport.iata_code">
            {{ airport.city || airport.name }} · {{ airport.iata_code }}
          </option>
        </select>
      </label>

      <button type="button" class="swap-button" @click="swap">⇄</button>

      <label>
        目的地
        <select v-model="local.destination">
          <option value="">请选择机场</option>
          <option v-for="airport in airports" :key="airport.iata_code" :value="airport.iata_code">
            {{ airport.city || airport.name }} · {{ airport.iata_code }}
          </option>
        </select>
      </label>

      <label>
        出发日期
        <input v-model="local.departure_date" type="date" />
      </label>

      <label>
        成人
        <input v-model.number="local.adult_count" type="number" min="1" max="9" />
      </label>

      <label>
        儿童
        <input v-model.number="local.child_count" type="number" min="0" max="8" />
      </label>

      <label>
        婴儿
        <input v-model.number="local.infant_count" type="number" min="0" max="4" />
      </label>

      <label>
        舱位
        <select v-model="local.cabin_class">
          <option value="ECONOMY">经济舱</option>
          <option value="PREMIUM_ECONOMY">高端经济舱</option>
          <option value="BUSINESS">商务舱</option>
          <option value="FIRST">头等舱</option>
        </select>
      </label>
    </div>

    <div class="search-panel__toolbar">
      <label class="inline-check">
        <input v-model="local.include_seat_selection" type="checkbox" />
        报价中包含选座权益
      </label>
      <label class="inline-number">
        托运行李件数
        <input v-model.number="local.checked_baggage_pieces" type="number" min="0" max="9" />
      </label>
      <button class="button button-primary" type="submit" :disabled="!isReady">
        {{ submitText || '搜索航班' }}
      </button>
    </div>

    <p v-if="errorMessage" class="form-error">{{ errorMessage }}</p>
  </form>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'

const props = defineProps({
  modelValue: {
    type: Object,
    default: () => ({})
  },
  airports: {
    type: Array,
    default: () => []
  },
  submitText: {
    type: String,
    default: '搜索航班'
  }
})

const emit = defineEmits(['update:modelValue', 'submit'])

const errorMessage = ref('')

const local = reactive({
  origin: '',
  destination: '',
  departure_date: '',
  adult_count: 1,
  child_count: 0,
  infant_count: 0,
  cabin_class: 'ECONOMY',
  checked_baggage_pieces: 0,
  include_seat_selection: false,
  ...props.modelValue
})

watch(
  () => props.modelValue,
  (value) => Object.assign(local, value || {}),
  { deep: true }
)

watch(
  local,
  (value) => {
    errorMessage.value = ''
    emit('update:modelValue', { ...value })
  },
  { deep: true }
)

const isReady = computed(() => {
  return Boolean(local.origin && local.destination && local.departure_date)
})

function swap() {
  const nextOrigin = local.destination
  local.destination = local.origin
  local.origin = nextOrigin
}

function submit() {
  const origin = (local.origin || '').trim()
  const destination = (local.destination || '').trim()
  const departureDate = (local.departure_date || '').trim()

  if (!origin) {
    errorMessage.value = '请选择出发地机场'
    return
  }
  if (!destination) {
    errorMessage.value = '请选择目的地机场'
    return
  }
  if (origin === destination) {
    errorMessage.value = '出发地与目的地不能相同'
    return
  }
  if (!departureDate) {
    errorMessage.value = '请选择出发日期'
    return
  }
  if (!Number.isFinite(local.adult_count) || local.adult_count < 1) {
    errorMessage.value = '成人数量至少为 1'
    return
  }
  emit('submit', { ...local })
}
</script>

<style scoped>
.form-error {
  margin: 12px 0 0;
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(239, 68, 68, 0.08);
  color: rgba(239, 68, 68, 1);
  font-size: 13px;
}
</style>
