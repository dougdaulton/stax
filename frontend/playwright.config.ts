import { defineConfig, devices } from "@playwright/test";

// Browser smoke tests against demo mode: demo logins and the
// fictional Rivera household, so they need no secrets and no live feeds.
// Starts the API (on SQLite unless E2E_DATABASE_URL is set) and the built screens.
// Run `pnpm build` first; CI does.
const DB = process.env.E2E_DATABASE_URL ?? "sqlite+aiosqlite:///./e2e.db";
const backendEnv = `DEMO=1 DATABASE_URL='${DB}' AUTH_URL=http://localhost:3000`;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command:
        `cd ../backend && ${backendEnv} uv run alembic upgrade head && ` +
        `${backendEnv} uv run uvicorn app.main:create_app --factory --port 8000`,
      url: "http://localhost:8000/api/v1/health",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      command: "pnpm start",
      env: { API_INTERNAL_URL: "http://localhost:8000", PORT: "3000" },
      url: "http://localhost:3000/login",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
});
