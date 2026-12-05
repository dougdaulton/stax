import { expect, test, type Page } from "@playwright/test";

// Browser smoke tests against demo mode (DEMO=1): the fictional Rivera
// household, one button for the admin and one per crew member.

async function enterAsAdmin(page: Page) {
  await page.goto("/login");
  await page.getByRole("button", { name: "Enter as admin" }).click();
  await expect(page).toHaveURL(/\/tasks$/);
  await expect(page.getByRole("heading", { level: 1, name: "Tasks" })).toBeVisible();
}

test("signed-out visitors land on the login page with the demo", async ({ page }) => {
  await page.goto("/tasks");
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByRole("heading", { name: "Explore the demo" })).toBeVisible();
});

test("the admin quick-adds a task and finds it on the master list", async ({ page }) => {
  await enterAsAdmin(page);
  const title = `Smoke test ${Date.now()}`;
  await page.getByRole("textbox", { name: "Quick add task" }).fill(`${title} !p1 $15 #smoke`);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText(title)).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Quick add task" })).toHaveValue("");
  await page.screenshot({ path: "test-results/screenshots/tasks.png" });
});

test("a crew member enters as themselves and sees only their jobs", async ({ page }) => {
  await page.goto("/login");
  // The persona buttons read "<name> Member" or "<name> Captain".
  await page.getByRole("button", { name: /Member$/ }).first().click();
  await expect(page).toHaveURL(/\/jobs$/);
  await expect(page.getByRole("heading", { level: 1, name: "My Jobs" })).toBeVisible();
  // The admin's master list is private.
  await page.goto("/tasks");
  await expect(page.getByRole("textbox", { name: "Quick add task" })).toHaveCount(0);
  await page.screenshot({ path: "test-results/screenshots/jobs.png" });
});

test("the sign-in link page doesn't sign in until its button is pressed", async ({ page }) => {
  await page.goto("/auth/verify?token=not-a-real-token");
  await expect(page.getByRole("heading", { name: "Finish signing in" })).toBeVisible();
  await page.getByRole("button", { name: "Sign in to Stax" }).click();
  // Next.js adds an empty route-announcer alert of its own, so pick ours by its text.
  await expect(
    page.getByRole("alert").filter({ hasText: "invalid or has expired" })
  ).toBeVisible();
});
