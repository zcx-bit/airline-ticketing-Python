<template>
  <div class="seat-grid-wrap" v-if="seatMap">
    <div class="seat-grid-legend">
      <span class="seat-chip is-available">可选</span>
      <span class="seat-chip is-selected">本订单已选</span>
      <span class="seat-chip is-occupied">已占用</span>
      <span class="seat-chip is-blocked">不可选</span>
    </div>
    <div class="seat-grid">
      <button
        v-for="seat in seatMap.seats"
        :key="seat.seat_layout_id"
        class="seat-chip"
        :class="seatClass(seat)"
        :disabled="seat.status === 'OCCUPIED' || seat.status === 'BLOCKED'"
        @click="$emit('select', seat)"
      >
        <span>{{ seat.seat_display }}</span>
        <small>{{ seat.seat_type }}</small>
      </button>
    </div>
  </div>
</template>

<script setup>
defineProps({
  seatMap: {
    type: Object,
    default: null
  }
})

defineEmits(['select'])

function seatClass(seat) {
  return {
    'is-available': seat.status === 'AVAILABLE',
    'is-selected': seat.status === 'SELECTED_BY_ORDER',
    'is-occupied': seat.status === 'OCCUPIED',
    'is-blocked': seat.status === 'BLOCKED'
  }
}
</script>
