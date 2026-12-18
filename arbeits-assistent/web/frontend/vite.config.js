import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Gebaut wird nach web/dist – diese Dateien liefert der Python-Server aus (kein Node.js auf dem Laptop nötig).
export default defineConfig({
  plugins: [react()],
  build: { outDir: '../dist', emptyOutDir: true, chunkSizeWarningLimit: 1500 },
  server: { proxy: { '/api': 'http://127.0.0.1:8502' } },
})
