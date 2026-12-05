import { defineConfig } from '@playwright/test';

/**
 * Optional browser smoke harness for local Studio verification.
 * Uses offline_template-friendly assumptions; does not call paid AI.
 * Artifacts: data/test-artifacts/playwright/ (gitignored).
 *
 * Run (from frontend/): npx playwright test -c playwright.smoke.config.ts
 * Requires backend on :8000 and Vite on :5173, or adjust baseURL.
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  retries: 0,
  use: {
    baseURL: 'http://127.0.0.1:5173',
    trace: 'off',
    screenshot: 'only-on-failure',
    video: 'off',
  },
  outputDir: '../data/test-artifacts/playwright/test-results',
  reporter: [['list'], ['html', { outputFolder: '../data/test-artifacts/playwright/report', open: 'never' }]],
});
