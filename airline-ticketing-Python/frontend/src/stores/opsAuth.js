import { computed, reactive } from 'vue'

const OPS_TOKEN_KEY = 'ops_token'
const OPS_USER_KEY = 'ops_user'

function parseJSON(raw, fallback) {
  try {
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}

const state = reactive({
  token: localStorage.getItem(OPS_TOKEN_KEY) || '',
  user: parseJSON(localStorage.getItem(OPS_USER_KEY), null)
})

function persist() {
  if (state.token) {
    localStorage.setItem(OPS_TOKEN_KEY, state.token)
  } else {
    localStorage.removeItem(OPS_TOKEN_KEY)
  }

  if (state.user) {
    localStorage.setItem(OPS_USER_KEY, JSON.stringify(state.user))
  } else {
    localStorage.removeItem(OPS_USER_KEY)
  }
}

export function useOpsAuthStore() {
  const isAuthenticated = computed(() => Boolean(state.token))

  function setLogin(payload) {
    state.token = payload?.token || ''
    state.user = payload?.user || null
    persist()
  }

  function setUser(user) {
    state.user = user || null
    persist()
  }

  function logout() {
    state.token = ''
    state.user = null
    persist()
  }

  return {
    state,
    isAuthenticated,
    setLogin,
    setUser,
    logout
  }
}
