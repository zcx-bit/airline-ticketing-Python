function isPlainObject(value) {
  return Object.prototype.toString.call(value) === '[object Object]'
}

function stringifyLeaf(value) {
  if (value == null) return ''
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return ''
}

function collectMessages(value, prefix = '') {
  if (Array.isArray(value)) {
    return value.flatMap((item) => collectMessages(item, prefix))
  }
  if (isPlainObject(value)) {
    return Object.entries(value).flatMap(([key, nested]) => {
      const label = key === 'non_field_errors' ? '' : key
      const nextPrefix = prefix || label
      return collectMessages(nested, nextPrefix)
    })
  }

  const leaf = stringifyLeaf(value)
  if (!leaf) return []
  return [prefix ? `${prefix}: ${leaf}` : leaf]
}

export function extractApiErrorMessage(data, fallback = '请求失败') {
  if (!data) return fallback

  if (typeof data === 'string') {
    return data || fallback
  }

  if (Array.isArray(data)) {
    return collectMessages(data).join('；') || fallback
  }

  if (!isPlainObject(data)) {
    return fallback
  }

  const direct = data.message || data.detail || data.error
  if (typeof direct === 'string' && direct.trim()) {
    return direct.trim()
  }

  const messages = collectMessages(data).filter(Boolean)
  return messages.join('；') || fallback
}
