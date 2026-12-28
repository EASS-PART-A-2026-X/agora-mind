import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/guard.ts",
  timeout: 240000,
  expect: { timeout: 15000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: "http://localhost:8603",
    actionTimeout: 150000,
    viewport: { width: 1440, height: 1000 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
