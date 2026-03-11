<template>
  <section class="offer-card" v-if="offer">
    <div class="offer-card__header">
      <div>
        <p class="eyebrow">{{ offer.offer_version }}</p>
        <h3>当前报价 · {{ offer.flight.flight_display }}</h3>
        <p class="subtle">{{ offer.flight.origin.city }} → {{ offer.flight.destination.city }} · 锁价剩余 {{ offer.remaining_seconds }} 秒</p>
      </div>
      <div class="offer-total">
        {{ formatCurrency(offer.pricing.grand_total, offer.currency) }}
      </div>
    </div>

    <div class="offer-breakdown">
      <div>
        <span>票面价</span>
        <strong>{{ formatCurrency(offer.pricing.base_total, offer.currency) }}</strong>
      </div>
      <div>
        <span>税费</span>
        <strong>{{ formatCurrency(offer.pricing.taxes_total, offer.currency) }}</strong>
      </div>
      <div>
        <span>附加费</span>
        <strong>{{ formatCurrency(offer.pricing.surcharges_total, offer.currency) }}</strong>
      </div>
      <div>
        <span>增值服务</span>
        <strong>{{ formatCurrency(offer.pricing.ancillaries_total, offer.currency) }}</strong>
      </div>
    </div>

    <div class="stack-section">
      <h4>动态因子</h4>
      <div class="factor-list">
        <div v-for="factor in offer.pricing.factors" :key="factor.code" class="factor-chip">
          <strong>{{ factor.label }}</strong>
          <span>{{ factor.multiplier || factor.value || factor.code }}</span>
        </div>
      </div>
    </div>

    <div class="stack-section">
      <h4>票规快照</h4>
      <div class="rules-grid">
        <div>
          <span class="info-label">退票</span>
          <p>{{ offer.fare_rules_snapshot.refund_allowed ? '允许' : '不允许' }}</p>
        </div>
        <div>
          <span class="info-label">改签</span>
          <p>{{ offer.fare_rules_snapshot.change_allowed ? '允许' : '不允许' }}</p>
        </div>
        <div>
          <span class="info-label">舱位限制</span>
          <p>{{ offer.fare_rules_snapshot.allow_same_cabin_only ? '仅限同舱改签' : '可跨舱位改签' }}</p>
        </div>
        <div>
          <span class="info-label">备注</span>
          <p>{{ offer.fare_rules_snapshot.notes || '—' }}</p>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { formatCurrency } from '../../utils/formatters'

defineProps({
  offer: {
    type: Object,
    default: null
  }
})
</script>
