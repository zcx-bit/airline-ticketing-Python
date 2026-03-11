import { extractApiErrorMessage } from './errorMessage'

export function unwrapEnvelope(data) {
  if (!data || data.success !== true) {
    const message = extractApiErrorMessage(data, '请求失败')
    throw new Error(message)
  }
  return data.content
}
