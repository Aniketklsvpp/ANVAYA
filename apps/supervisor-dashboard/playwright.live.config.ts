import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  testMatch: /live-integration\.spec\.ts/,
  timeout: 45_000,
  retries: 0,
  use: {
    baseURL: process.env.ANVAYA_LIVE_DASHBOARD_URL ?? "http://localhost:5173",
    headless: true,
  },
});
