import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    // The Django template (backend/apps/panel/templates/panel/index.html)
    // reads this manifest to find the hashed entrypoint filenames --
    // see backend/apps/panel/vite_assets.py.
    manifest: true,
  },
})
