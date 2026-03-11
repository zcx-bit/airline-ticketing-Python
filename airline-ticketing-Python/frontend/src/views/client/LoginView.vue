<template>
  <section class="auth-page">
    <div class="auth-card card-surface">
      <p class="eyebrow">客户端登录</p>
      <h1>手机号验证码登录</h1>
      <p class="subtle">登录后可继续完成预订、下单、退改签与出行服务操作。当前测试环境验证码固定为 123456。</p>

      <label>
        手机号
        <input v-model="mobile" placeholder="请输入手机号" />
      </label>
      <label>
        验证码
        <input v-model="code" placeholder="123456" />
      </label>

      <div class="button-row button-row--stretch">
        <button class="button button-secondary" @click="handleSendCode">发送验证码</button>
        <button class="button button-primary" @click="handleLogin">登录并继续</button>
      </div>

      <div class="helper-card">
        <strong>为什么登录后再跳转？</strong>
        <p>因为确认预订、下单、退改签、Journey 都需要和当前 member 绑定。登录成功后会自动回到原始目标页。</p>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { loginWithCode, sendLoginCode } from '../../api/member'
import { useAuthStore } from '../../stores/auth'
import { useNoticeStore } from '../../stores/notice'
import { navigate, useRouteState } from '../../router'

const routeState = useRouteState()
const notices = useNoticeStore()
const auth = useAuthStore()

const mobile = ref(auth.state.member?.mobile || '')
const code = ref('123456')

async function handleSendCode() {
  try {
    await sendLoginCode(mobile.value)
    notices.success('验证码已发送', '开发模式固定验证码：123456')
  } catch (error) {
    notices.error('发送验证码失败', error.message)
  }
}

async function handleLogin() {
  try {
    const payload = await loginWithCode(mobile.value, code.value)
    auth.setLogin(payload)
    notices.success('登录成功', '正在回到你的业务页面')
    navigate(routeState.query.redirect || '/')
  } catch (error) {
    notices.error('登录失败', error.message)
  }
}
</script>
