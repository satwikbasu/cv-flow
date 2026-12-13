import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The built files are committed, so installing the Python package needs no Node.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../src/cvflow/ui/static',
    emptyOutDir: true,
    assetsInlineLimit: 0, // the page's security rules do not allow inline fonts
    chunkSizeWarningLimit: 800,
  },
  server: { proxy: { '/api': 'http://127.0.0.1:8431', '/ext': 'http://127.0.0.1:8431' } },
})
