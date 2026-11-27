import { defineConfig } from 'vite'

export default defineConfig({
  // Relative asset paths so the same build works packed in an .ehpk, served
  // by the backend under /app/, or from the Vite dev server.
  base: './',
  server: { host: true, port: 5173 },
  build: { target: 'es2022', assetsInlineLimit: 0 },
})
