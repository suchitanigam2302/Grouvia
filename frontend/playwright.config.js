import { defineConfig } from '@playwright/test'

const url = 'http://127.0.0.1:8020'

// Builds the frontend and starts the real backend with a scripted AI. PostgreSQL must be running.
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  forbidOnly: Boolean(process.env.CI),
  // On GitHub, failed tests appear on the page of the run.
  reporter: process.env.CI ? [['github'], ['line']] : 'list',
  use: {
    baseURL: url,
    trace: 'retain-on-failure',
    // Set E2E_CHANNEL=msedge or chrome to use an installed browser instead of downloading one.
    channel: process.env.E2E_CHANNEL,
  },
  webServer: {
    command:
      'npm run build && uv run --project ../backend --directory ../backend python -m tests.e2e_server',
    url: `${url}/api/health`,
    timeout: 90_000,
    reuseExistingServer: false,
  },
})
