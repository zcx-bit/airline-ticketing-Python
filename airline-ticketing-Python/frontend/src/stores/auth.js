import { computed, reactive } from 'vue'

const AUTH_TOKEN_KEY = 'token'
const AUTH_MEMBER_KEY = 'member'

function parseJSON(raw, fallback) {
  try {
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}

const state = reactive({
  token: localStorage.getItem(AUTH_TOKEN_KEY) || '',
  member: parseJSON(localStorage.getItem(AUTH_MEMBER_KEY), null)
})

function persist() {
  if (state.token) {
    localStorage.setItem(AUTH_TOKEN_KEY, state.token)
  } else {
    localStorage.removeItem(AUTH_TOKEN_KEY)
  }

  if (state.member) {
    localStorage.setItem(AUTH_MEMBER_KEY, JSON.stringify(state.member))
  } else {
    localStorage.removeItem(AUTH_MEMBER_KEY)
  }
}

export function useAuthStore() {
  const isAuthenticated = computed(() => Boolean(state.token))

  function setLogin(payload) {
    state.token = payload?.token || ''
    state.member = payload ? { id: payload.id, mobile: payload.mobile } : null
    persist()
  }

  function logout() {
    state.token = ''
    state.member = null
    persist()
  }

  return {
    state,
    isAuthenticated,
    setLogin,
    logout
  }
}
