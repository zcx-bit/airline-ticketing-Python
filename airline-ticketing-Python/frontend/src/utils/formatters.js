export function formatCurrency(value, currency = 'CNY') {
  const numeric = Number(value || 0)
  return new Intl.NumberFormat('zh-CN', {
    style: 'currency',
    currency,
    maximumFractionDigits: 2
  }).format(Number.isFinite(numeric) ? numeric : 0)
}

export function formatDate(value) {
  if (!value) return '-'
  return value
}

export function formatTime(value) {
  if (!value) return '-'
  return String(value).slice(0, 5)
}

export function routeLabel(flightLike) {
  const origin = flightLike?.origin?.iata_code || flightLike?.flight_snapshot?.origin?.iata_code || '-'
  const destination = flightLike?.destination?.iata_code || flightLike?.flight_snapshot?.destination?.iata_code || '-'
  return `${origin} → ${destination}`
}

export function flightDisplay(flightLike) {
  return flightLike?.flight_display || `${flightLike?.airline_code || ''}${flightLike?.flight_no || ''}` || '-'
}

export function clone(value) {
  return JSON.parse(JSON.stringify(value))
}

export function makeIdempotencyKey(prefix = 'web') {
  return `${prefix}_${Date.now()}_${Math.random().toString(16).slice(2, 8)}`
}
