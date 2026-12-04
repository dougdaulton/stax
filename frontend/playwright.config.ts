import { defineConfig, devices } from "@playwright/test";

// Browser smoke tests against demo mode: demo logins and the
// fictional Rivera household, so they need no secrets and no live feeds.
// Starts the API and the built screens. sane-core runs only on Postgres: the
// default is the dev database (scripts/dev.sh starts it); E2E_DATABASE_URL
// points it elsewhere (CI uses its own service).
// Run `pnpm build` first; CI does.
const DB =
  process.env.E2E_DATABASE_URL ?? "postgresql+asyncpg://stax:stax@localhost:5432/stax";
// The sane-core keys are throwaway values for this local run only.
const saneEnv =
  "SECRET_KEY=e2e-only-secret-key-0000000000000000000000000000 " +
  "CONNECTIONS_MASTER_KEY=ZTJlLW9ubHktY29ubmVjdGlvbnMta2V5LTAwMDAwMDA= " +
  "REGISTRY_HEALTH_INTERVAL_SECONDS=0 I18N_OVERRIDES_REFRESH_SECONDS=0";
const backendEnv = `DEMO=1 DATABASE_URL='${DB}' AUTH_URL=http://localhost:3000 ${saneEnv}`;

export default defineConfig({
  testDir: "./e2e",
  // The accessibility gate runs on its own (playwright.a11y.config.ts).
  testIgnore: "a11y.spec.ts",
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
        `cd ../backend && ${backendEnv} uv run python -m sane_core.cli db upgrade && ` +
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
