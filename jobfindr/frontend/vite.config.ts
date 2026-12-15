import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitest/config'

const here = (p: string) => fileURLToPath(new URL(p, import.meta.url))

// Two entry points: the static marketing page at / and the React application at /app/.
export default defineConfig({
  plugins: [react()],
  server: { host: '0.0.0.0', port: 5173, proxy: { '/api': { target: process.env.VITE_API_PROXY || 'http://localhost:8000', changeOrigin: false } } },
  build: { rollupOptions: { input: { main: here('./index.html'), app: here('./app/index.html') } } },
  test: { environment: 'jsdom', globals: true, setupFiles: ['src/test-setup.ts'] },
})
