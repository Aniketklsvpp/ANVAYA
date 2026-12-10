import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  testIgnore: /.*live-integration\.spec\.ts/,
  timeout: 30_000,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:4173",
    headless: true,
  },
  webServer: [
    {
      command: "npm run dev -- --host 127.0.0.1 --port 4173",
      url: "http://127.0.0.1:4173",
      reuseExistingServer: false,
      env: {
        VITE_ANVAYA_DASHBOARD_MODE: "demo_mock",
      },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 4174",
      url: "http://127.0.0.1:4174",
      reuseExistingServer: false,
      env: {
        VITE_ANVAYA_DASHBOARD_MODE: "live",
        VITE_ANVAYA_API_BASE_URL: "http://127.0.0.1:4174/api/v1",
        VITE_ANVAYA_HOSPITAL_ID: "11111111-1111-1111-1111-111111111111",
        VITE_ANVAYA_BRANCH_ID: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        VITE_ANVAYA_SUPERVISOR_JWT: "e2e-test-supervisor-jwt",
      },
    },
  ],
});
