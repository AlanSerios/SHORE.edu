import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const apiTarget = process.env.SHORE_API_TARGET || 'http://127.0.0.1:5000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), {
    name: 'public-build-version',
    generateBundle() {
      this.emitFile({ type: 'asset', fileName: 'version.json', source: JSON.stringify({ commit: process.env.VERCEL_GIT_COMMIT_SHA || 'local' }) });
    },
  }],
  server: {
    // Proxy /api requests to local Flask backend during development.
    // When deployed to Vercel, vercel.json handles the proxy to Render.
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: true,
      }
    }
  }
})
