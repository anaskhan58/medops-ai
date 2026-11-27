import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests against a RUNNING stack (default: the Docker Compose stack on :3001).
 *   docker compose up -d --build   (repo root)
 *   npm run e2e                    (frontend/)
 * Point elsewhere with E2E_BASE_URL / E2E_API_URL. The tests create synthetic documents.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  expect: { timeout: 15_000 },
  workers: 1, // one shared database: run in order
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3001",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
