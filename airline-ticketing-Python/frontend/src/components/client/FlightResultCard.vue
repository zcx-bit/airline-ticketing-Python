<template>
  <article class="flight-card">
    <div class="flight-card__top">
      <div>
        <p class="eyebrow">{{ flight.flight_display }}</p>
        <h3>{{ routeLabel(flight) }}</h3>
        <p class="subtle">{{ flight.origin.city || flight.origin.name }} → {{ flight.destination.city || flight.destination.name }}</p>
      </div>
      <div class="flight-card__meta">
        <strong>{{ formatTime(flight.scheduled_departure_time) }}</strong>
        <span>—</span>
        <strong>{{ formatTime(flight.scheduled_arrival_time) }}</strong>
      </div>
    </div>

    <div class="flight-card__body">
      <div class="flight-card__info-grid">
        <div>
          <span class="info-label">日期</span>
          <p>{{ flight.departure_date }}</p>
        </div>
        <div>
          <span class="info-label">机型</span>
          <p>{{ flight.aircraft.code }} · {{ flight.aircraft.model || 'Aircraft' }}</p>
        </div>
        <div>
          <span class="info-label">库存估算</span>
          <p>{{ flight.inventory_preview.available_estimate }} 座</p>
        </div>
      </div>
      <div class="flight-card__actions">
        <button class="button button-secondary" @click="$emit('quote', flight)">查看报价</button>
        <button class="button button-primary" @click="$emit('book', flight)">立即预订</button>
      </div>
    </div>
  </article>
</template>

<script setup>
import { formatTime, routeLabel } from '../../utils/formatters'

defineProps({
  flight: {
    type: Object,
    required: true
  }
})

defineEmits(['quote', 'book'])
</script>
