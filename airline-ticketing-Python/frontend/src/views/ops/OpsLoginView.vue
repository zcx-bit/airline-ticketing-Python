<template>
  <section class="page-section ops-login-shell">
    <div class="ops-login-copy card-surface">
      <p class="eyebrow">运营后台</p>
      <h1>运营后台登录</h1>
      <p class="subtle">
        面向运营场景聚合基础数据、交易、服务保障、Journey、定价与 Agent 能力。
        支持统一视角查看与审计关键链路状态。
      </p>
      <div class="feature-stack">
        <article class="feature-card">
          <h3>分角色登录</h3>
          <p>客户端登录与后台登录彻底分离，避免把 member token 混进运营接口。</p>
        </article>
        <article class="feature-card">
          <h3>后台聚合接口</h3>
          <p>不再由页面拼很多零散接口，而是由后端先整理成更适合运营视角的 payload。</p>
        </article>
        <article class="feature-card">
          <h3>默认管理员账号</h3>
          <p><code>admin / admin123</code>（仅本地开发环境）。首次登录会自动初始化管理员。</p>
        </article>
      </div>
    </div>

    <div class="card-surface auth-card ops-auth-card">
      <p class="eyebrow">Operations Console</p>
      <h2>管理员登录</h2>
      <form class="stack-column" @submit.prevent="submit">
        <label class="field-label">
          <span>用户名</span>
          <input v-model="form.username" class="field-input" placeholder="admin" />
        </label>
        <label class="field-label">
          <span>密码</span>
          <input v-model="form.password" type="password" class="field-input" placeholder="admin123" />
        </label>
        <button class="button button-primary" :disabled="submitting">{{ submitting ? '登录中...' : '进入运营端' }}</button>
      </form>
      <div class="helper-card">
        <strong>模块范围</strong>
        <p>总览 / 基础数据 / 交易与库存 / 服务保障 / Journey / 定价 / Agent / 监控运维 / 系统诊断。</p>
      </div>
    </div>
  </section>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouteState, navigate } from '../../router'
import { opsLogin } from '../../api/ops'
import { useOpsAuthStore } from '../../stores/opsAuth'
import { useNoticeStore } from '../../stores/notice'

const route = useRouteState()
const notices = useNoticeStore()
const opsAuth = useOpsAuthStore()
const submitting = ref(false)

const form = reactive({
  username: 'admin',
  password: 'admin123'
})

async function submit() {
  submitting.value = true
  try {
    const payload = await opsLogin(form)
    opsAuth.setLogin(payload)
    notices.success('后台登录成功')
    navigate(route.query.redirect || '/ops/dashboard')
  } catch (error) {
    notices.error('后台登录失败', error.message)
  } finally {
    submitting.value = false
  }
}
</script>
