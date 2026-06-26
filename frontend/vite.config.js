import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In dev the frontend calls "/api/..." and Vite proxies to the FastAPI server,
// stripping the "/api" prefix. This avoids CORS entirely during development.
// For production, set VITE_API_BASE to the deployed API URL instead.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
    },
  },
})
