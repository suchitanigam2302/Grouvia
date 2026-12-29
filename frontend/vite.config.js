import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// The browser only talks to Vite, which passes /api/... on to FastAPI. The browser sees one
// origin, so the API needs no CORS settings.
const proxy = {
  '/api': {
    target: process.env.API_URL ?? 'http://127.0.0.1:8001',
    rewrite: (path) => path.replace(/^\/api/, ''),
  },
}

export default defineConfig({
  plugins: [react()],
  server: { port: 5174, strictPort: true, proxy },
  preview: { port: 5174, strictPort: true, proxy },
  test: {
    include: ['src/**/*.test.{js,jsx}'],
    environment: 'jsdom',
    setupFiles: './src/test/setup.js',
  },
})
