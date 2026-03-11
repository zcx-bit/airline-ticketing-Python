import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  // You can set VITE_API_BASE_URL in .env files.
  // For local dev without CORS hassle, you can also enable the proxy below.
  const useProxy = process.env.VITE_USE_PROXY === '1'

  return {
    plugins: [vue()],
    server: {
      port: 5173,
      host: true,
      proxy: useProxy
        ? {
            '/health': 'http://localhost:8000',
            '/member': 'http://localhost:8000',
            '/business': 'http://localhost:8000',
            '/ops': 'http://localhost:8000'
          }
        : undefined
    }
  }
})
