import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Die Grundschrift gleich mitladen, damit der Text nicht erst in einer anderen Schrift erscheint
const schriftVorladen = {
  name: 'schrift-vorladen',
  transformIndexHtml: { order: 'post', handler(_, { bundle }) {
    const datei = Object.keys(bundle || {}).find((n) => /manrope-latin-wght-normal.*\.woff2$/.test(n))
    return datei ? [{ tag: 'link', attrs: { rel: 'preload', as: 'font', type: 'font/woff2', href: `/${datei}`, crossorigin: '' }, injectTo: 'head-prepend' }] : []
  } },
}

// Gebaut wird nach web/dist – diese Dateien liefert der Python-Server aus (kein Node.js auf dem Laptop nötig).
export default defineConfig({
  plugins: [react(), schriftVorladen],
  build: {
    outDir: '../dist', emptyOutDir: true, assetsInlineLimit: 0,
    rollupOptions: { output: { manualChunks: (id) => (/node_modules\/(react|react-dom|scheduler|react-router|react-router-dom|@remix-run)\//.test(id) ? 'react' : undefined) } },
  },
  server: { proxy: { '/api': 'http://127.0.0.1:8502' } },
})
