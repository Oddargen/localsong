import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The dev server only ever talks to the local backend. No CDN, no external
// host: everything the interface needs is bundled.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8420', changeOrigin: false },
      '/ws': { target: 'ws://127.0.0.1:8420', ws: true, changeOrigin: false },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 1200,
  },
})
