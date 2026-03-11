import axios from 'axios'
import { extractApiErrorMessage } from './errorMessage'

const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export const api = axios.create({
  baseURL,
  timeout: 10000
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers = config.headers || {}
    // Server reads member token from header "token".
    config.headers.token = token
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const data = error?.response?.data
    if (data !== undefined) {
      return Promise.reject(new Error(extractApiErrorMessage(data, '请求失败')))
    }
    return Promise.reject(error)
  }
)
