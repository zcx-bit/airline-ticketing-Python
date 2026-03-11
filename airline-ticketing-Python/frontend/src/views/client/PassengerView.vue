<template>
  <section class="page-section narrow-page">
    <div class="card-surface">
      <div class="section-header">
        <div>
          <h1>乘机人管理</h1>
          <p>将常用乘机人维护为独立档案，供下单、值机、选座与托运等场景复用。</p>
        </div>
        <button class="button button-secondary" @click="resetForm">新增乘机人</button>
      </div>

      <div class="split-panel">
        <div>
          <div v-if="!passengers.length" class="empty-state compact-empty">
            <strong>暂无乘机人</strong>
            <p>先添加常用乘机人，后续下单时才能快速选择。</p>
          </div>
          <table v-else class="data-table">
            <thead>
              <tr>
                <th>姓名</th>
                <th>证件号</th>
                <th>类型</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in passengers" :key="item.id">
                <td>{{ item.name }}</td>
                <td class="mono">{{ item.id_card }}</td>
                <td>{{ item.passenger_type }}</td>
                <td class="table-actions">
                  <button class="button-link" @click="editPassenger(item)">编辑</button>
                  <button class="button-link danger-link" @click="removePassenger(item)">删除</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <form class="embedded-form" @submit.prevent="submitPassenger">
          <h3>{{ form.id ? '编辑乘机人' : '新增乘机人' }}</h3>
          <label>
            姓名
            <input v-model="form.name" required />
          </label>
          <label>
            证件号
            <input v-model="form.id_card" required />
          </label>
          <label>
            类型
            <select v-model="form.passenger_type">
              <option value="ADULT">成人</option>
              <option value="CHILD">儿童</option>
            </select>
          </label>
          <div class="button-row">
            <button class="button button-primary" type="submit">保存</button>
            <button class="button button-secondary" type="button" @click="resetForm">清空</button>
          </div>
        </form>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { deletePassenger, listPassengers, savePassenger } from '../../api/member'
import { useNoticeStore } from '../../stores/notice'

const notices = useNoticeStore()
const passengers = ref([])
const form = reactive({ id: null, name: '', id_card: '', passenger_type: 'ADULT' })

async function loadPassengers() {
  try {
    passengers.value = await listPassengers()
  } catch (error) {
    notices.error('加载乘机人失败', error.message)
  }
}

function editPassenger(item) {
  Object.assign(form, item)
}

function resetForm() {
  Object.assign(form, { id: null, name: '', id_card: '', passenger_type: 'ADULT' })
}

async function submitPassenger() {
  try {
    await savePassenger({ ...form })
    notices.success(form.id ? '乘机人已更新' : '乘机人已新增')
    resetForm()
    await loadPassengers()
  } catch (error) {
    notices.error('保存失败', error.message)
  }
}

async function removePassenger(item) {
  if (!window.confirm(`确认删除乘机人 ${item.name} 吗？`)) return
  try {
    await deletePassenger(item.id)
    notices.success('乘机人已删除')
    await loadPassengers()
    if (form.id === item.id) {
      resetForm()
    }
  } catch (error) {
    notices.error('删除失败', error.message)
  }
}

onMounted(loadPassengers)
</script>
