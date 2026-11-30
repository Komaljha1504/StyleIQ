import { defineConfig, devices } from "@playwright/test";

// Runs against the real stack: Vite dev server (proxying /api) + FastAPI + PostgreSQL + the real CV model.
// Start the API first (see README), then: npm run test:e2e
// Real-model E2E is heavy. On low-memory machines (e.g. 8 GB RAM running Docker + the vision model) set
// E2E_SLOW=1 to scale timeouts; tests then run one at a time.
const slow = Number(process.env.E2E_SLOW ?? 0) > 1 ? Number(process.env.E2E_SLOW) : process.env.E2E_SLOW === "1" ? 4 : 1;
// E2E_PREVIEW=1 serves the production build (`npm run build` first) instead of the dev server: lighter on RAM.
const preview = process.env.E2E_PREVIEW === "1";

export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 240_000 * slow,
  expect: { timeout: 20_000 * slow },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? (preview ? "http://localhost:4173" : "http://localhost:5173"),
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : preview
      ? { command: "npm run preview", url: "http://localhost:4173", reuseExistingServer: true, timeout: 120_000 }
      : { command: "npm run dev", url: "http://localhost:5173", reuseExistingServer: true, timeout: 120_000 },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] }, testIgnore: /responsive.spec.ts/ },
    { name: "mobile", use: { ...devices["Pixel 7"] }, testMatch: /responsive\.spec\.ts/ },
  ],
});
