import { createApp } from 'vue'
import App from './App.vue'
import './styles.css'
import { startRouter } from './router'

startRouter()
createApp(App).mount('#app')
