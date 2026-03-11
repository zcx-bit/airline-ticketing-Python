import { reactive } from 'vue'

const state = reactive({
  notices: []
})

let seed = 1

export function useNoticeStore() {
  function push({ type = 'info', title = '', description = '', duration = 4000 }) {
    const id = seed++
    state.notices.push({ id, type, title, description })
    if (duration > 0) {
      window.setTimeout(() => remove(id), duration)
    }
    return id
  }

  function remove(id) {
    const index = state.notices.findIndex((item) => item.id === id)
    if (index >= 0) {
      state.notices.splice(index, 1)
    }
  }

  function success(title, description = '') {
    return push({ type: 'success', title, description })
  }

  function error(title, description = '') {
    return push({ type: 'error', title, description, duration: 5000 })
  }

  function info(title, description = '') {
    return push({ type: 'info', title, description })
  }

  return {
    state,
    push,
    remove,
    success,
    error,
    info
  }
}
