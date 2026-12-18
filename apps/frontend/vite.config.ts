/// <reference types="vitest/config" />
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// The code calls relative /api/... paths. In AWS, CloudFront sends /api/* to the
// backend on the same domain, so the build needs no API URL. In development the
// Vite dev server forwards /api to the backend instead.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const apiTarget = env.VITE_DEV_API_TARGET || 'http://localhost:8080'

  return {
    plugins: [react()],
    server: {
      port: 3000,
      proxy: {
        '/api': { target: apiTarget, changeOrigin: true },
      },
    },
    build: {
      outDir: 'dist',
      // Hashed file names under dist/assets/: they can be cached forever on S3 / CloudFront
      assetsDir: 'assets',
    },
    test: {
      environment: 'jsdom',
      setupFiles: './src/test/setup.ts',
      // The tests must not depend on the time zone of the machine
      env: { TZ: 'UTC' },
      clearMocks: true,
      restoreMocks: true,
    },
  }
})
