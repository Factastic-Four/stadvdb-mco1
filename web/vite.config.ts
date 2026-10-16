import { svelte } from '@sveltejs/vite-plugin-svelte'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [tailwindcss(), svelte()],
  resolve: {
    alias: {
      $lib: fileURLToPath(new URL('./src/lib', import.meta.url)),
    },
  },
  build: {
    // The app is served from localhost, so a few hundred kB per chunk is fine.
    chunkSizeWarningLimit: 700,
    rolldownOptions: {
      output: {
        // ECharts is most of the bundle; its own chunk keeps the app code small
        // and lets the browser cache the chart library separately.
        codeSplitting: {
          groups: [{ name: 'echarts', test: /node_modules\/(echarts|zrender)\// }],
        },
      },
    },
  },
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
})
