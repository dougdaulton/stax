import { defineConfig } from "@playwright/test";

import base from "./playwright.config";

// Accessibility gate: Playwright + axe-core at WCAG 2.1 A and AA over the
// main screens (e2e/a11y.spec.ts), on the same demo-mode servers as the
// smoke tests. `pnpm build` first, then `pnpm test:a11y`. CI runs it as the
// Accessibility job. Sane's own suite works the same way
// (tortu-community/sane core/docs/ACCESSIBILITY.md).
export default defineConfig({
  ...base,
  testMatch: "a11y.spec.ts",
  testIgnore: [],
  outputDir: "test-results/a11y",
  // An axe finding is a finding: no retries.
  retries: 0,
  reporter: process.env.CI ? [["list"], ["github"]] : "list",
});
