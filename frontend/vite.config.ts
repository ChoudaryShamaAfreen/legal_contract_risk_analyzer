import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const target = process.env.CG_API_TARGET || 'http://127.0.0.1:8000'
const proxy = { '/api': {target}, '/sample-contracts': {target} }
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: '127.0.0.1', proxy },
  build: {rollupOptions: {output: {manualChunks: {charts:['recharts']}}}},
  preview: { host: '127.0.0.1', proxy },
})
