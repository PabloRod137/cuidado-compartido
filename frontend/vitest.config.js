import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Separate from vite.config.js (which drives the production build the
// Django template consumes via the manifest) so `vitest` doesn't need
// the `build.manifest` option and the prod build doesn't need test
// settings. https://vitest.dev/config/
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/setupTests.js',
  },
})
