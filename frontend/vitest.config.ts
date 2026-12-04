import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// Unit tests only; the browser tests in e2e/ run under Playwright.
export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL(".", import.meta.url)) } },
  test: { include: ["test/**/*.test.ts"], environment: "node" },
});
