import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    maxWorkers: 2,
    // First paint of the real Ant components in jsdom can exceed 5 s on busy Windows hosts.
    testTimeout: 15000,
    restoreMocks: true,
    unstubGlobals: true,
  },
})
