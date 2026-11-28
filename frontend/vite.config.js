// AI-generated frontend implementation (entire file).
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: process.env.SIPWISE_BACKEND_URL || 'http://127.0.0.1:8000',
        configure(proxy) {
          proxy.on('error', (_error, _request, response) => {
            if (typeof response.writeHead !== 'function' || response.headersSent) return
            response.writeHead(503, { 'Content-Type': 'application/json' })
            response.end(JSON.stringify({ error: { code: 'BACKEND_UNAVAILABLE', message: 'The local SipWise backend is unavailable. Start it and try again.' } }))
          })
        }
      },
    },
  },
})
