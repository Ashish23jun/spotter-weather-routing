/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const API_TARGET = process.env.VITE_API_PROXY_TARGET ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': { target: API_TARGET, changeOrigin: true } },
  },
  build: {
    sourcemap: true,
    // MapLibre alone is ~1.1 MB minified (~315 kB gzip); it is split into its own cached chunk.
    chunkSizeWarningLimit: 1300,
    rollupOptions: {
      output: {
        // Keep the map engine in its own long-cached chunk, loaded with the lazy map. Match the
        // package's own folder only: pnpm also puts "maplibre-gl" in the path of packages that
        // depend on it (react-maplibre), and pulling those in would drag React into this chunk
        // and MapLibre onto the first paint.
        manualChunks: (id) =>
          /[\\/]node_modules[\\/]maplibre-gl[\\/]/.test(id) ? 'maplibre' : undefined,
      },
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
