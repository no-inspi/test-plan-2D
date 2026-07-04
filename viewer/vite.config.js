import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'path'

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
        teach: resolve(__dirname, 'teach.html'),
      },
    },
  },
  server: {
    proxy: { '/api': 'http://localhost:8000' },
  },
})
