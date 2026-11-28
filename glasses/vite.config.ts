import { defineConfig } from 'vite'

export default defineConfig({
  // Relative asset paths so the same build works packed in an .ehpk, served
  // by the backend under /app/, or from the Vite dev server.
  base: './',
  // A fixed, uncommon port: 5173 is every Vite project's default, and another
  // dev server there would load in the simulator instead of COURTCUE.
  server: { host: true, port: 5191, strictPort: true },
  build: { target: 'es2022', assetsInlineLimit: 0 },
})
