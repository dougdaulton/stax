/**
 * Accessibility gate for Stax's screens, in the style of Sane's
 * core/frontend/e2e/a11y.spec.ts (tortu-ai/sane, core/docs/ACCESSIBILITY.md).
 *
 * Every page below is scanned by axe-core with the WCAG 2.0 and 2.1 A and AA
 * rules, with the browser in the light and the dark color scheme, and any
 * violation fails the test. WCAG 2.1 AA is the gate. The run is in demo mode
 * (playwright.a11y.config.ts reuses the smoke tests' servers): the fictional
 * Rivera household and the demo logins.
 *
 * There are no exceptions. If one is ever needed (a design call nobody has
 * made yet), scope it to one rule on one selector with `.exclude()` or
 * `.disableRules()` on that page only, with a comment saying why and who
 * owns the decision, and call it out in the pull request.
 */
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page, type TestInfo } from "@playwright/test";

const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const THEMES = ["light", "dark"] as const;

/** Keeps the run hermetic: nothing leaves localhost. */
async function stayLocal(page: Page) {
  await page.route(/^https?:\/\/(?!localhost[:/]|127\.0\.0\.1[:/])/, (route) =>
    route.abort("blockedbyclient"),
  );
}

async function expectNoViolations(page: Page, testInfo: TestInfo, label: string) {
  await page.waitForLoadState("networkidle");
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  if (results.violations.length > 0) {
    await testInfo.attach(`axe-${label}.json`, {
      body: JSON.stringify(results.violations, null, 2),
      contentType: "application/json",
    });
  }
  const found = results.violations.map((v) => ({
    rule: v.id,
    impact: v.impact,
    help: v.help,
    nodes: v.nodes.map((n) => ({
      target: n.target.join(" "),
      summary: n.failureSummary,
    })),
  }));
  expect(found, `axe found WCAG A/AA violations on ${label}`).toEqual([]);
}

/**
 * Presses a demo sign-in button once the login page has settled. A press
 * that lands while the page is still loading can lose the redirect, so wait
 * for the network to go quiet first and give the redirect room.
 */
async function signIn(page: Page, button: { name: string | RegExp }, to: RegExp) {
  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await page.getByRole("button", button).first().click();
  await expect(page).toHaveURL(to, { timeout: 15_000 });
}

/** Signs in as the demo admin and waits for the master list. */
async function enterAsAdmin(page: Page) {
  await signIn(page, { name: "Enter as admin (demo / demo)" }, /\/tasks$/);
  await expect(page.getByRole("heading", { level: 1, name: "Tasks" })).toBeVisible();
}

/** The admin's screens: path and a label for the report. */
const ADMIN_PAGES = [
  ["/tasks", "tasks"],
  ["/projects", "projects"],
  ["/workdays", "workdays"],
  ["/chores", "chores"],
  ["/calendar", "calendar"],
  ["/matrix", "matrix"],
  ["/team", "team"],
  ["/settings", "settings"],
] as const;

for (const theme of THEMES) {
  test.describe(`signed out, ${theme}`, () => {
    test.use({ colorScheme: theme });

    test.beforeEach(async ({ page }) => {
      await stayLocal(page);
    });

    test("login", async ({ page }, testInfo) => {
      await page.goto("/login");
      await expect(page.getByRole("heading", { name: "Explore the demo" })).toBeVisible();
      await expectNoViolations(page, testInfo, `login-${theme}`);
    });

    test("login, a sign-in error", async ({ page }, testInfo) => {
      await page.goto("/login?error=Verification");
      // Next.js adds its own route announcer with role="alert", so match the message.
      await expect(
        page.getByRole("alert").filter({ hasText: "invalid or has expired" }),
      ).toBeVisible();
      await expectNoViolations(page, testInfo, `login-error-${theme}`);
    });

    test("sign-in link page", async ({ page }, testInfo) => {
      await page.goto("/login/verify?token=not-a-real-token");
      await expect(page.getByRole("heading", { name: "Finish signing in" })).toBeVisible();
      await expectNoViolations(page, testInfo, `verify-${theme}`);
    });
  });

  test.describe(`admin, ${theme}`, () => {
    test.use({ colorScheme: theme });

    test.beforeEach(async ({ page }) => {
      await stayLocal(page);
      await enterAsAdmin(page);
    });

    for (const [path, label] of ADMIN_PAGES) {
      test(label, async ({ page }, testInfo) => {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
        await expectNoViolations(page, testInfo, `${label}-${theme}`);
      });
    }
  });

  test.describe(`crew member, ${theme}`, () => {
    test.use({ colorScheme: theme });

    test("my jobs", async ({ page }, testInfo) => {
      await stayLocal(page);
      // The persona buttons read "<name> Member" or "<name> Captain".
      await signIn(page, { name: /Member$/ }, /\/jobs$/);
      await expect(page.getByRole("heading", { level: 1, name: "My Jobs" })).toBeVisible();
      await expectNoViolations(page, testInfo, `jobs-${theme}`);
    });
  });
}
