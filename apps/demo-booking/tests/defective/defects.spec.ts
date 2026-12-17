import { test, expect } from "@playwright/test";

test("F-01 defective: total not recomputed after seat change", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByLabel("Seats").selectOption("3");
  await expect(page.getByTestId("total")).toHaveText("120.00");
});

test("F-02 defective: end date excluded from range", async ({ page }) => {
  await page.goto("/results?date=2026-12-18&end=2026-12-20");
  await expect(page.getByTestId("nights").locator("li")).toHaveCount(2);
});

test("F-03 defective: promo does not reduce total", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByLabel("Promo code").fill("SAVE10");
  await page.getByRole("button", { name: "Apply promo" }).click();
  await expect(page.getByTestId("total")).toHaveText("120.00");
});

test("F-04 defective: confirmation does not echo guest name", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByLabel("Guest name").fill("Ada Lovelace");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.waitForURL("**/confirmation**");
  await expect(page.getByTestId("guest")).toHaveText("Guest");
});

test("F-05 defective: filters lost on return", async ({ page }) => {
  await page.goto("/search?date=2026-12-20");
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByRole("button", { name: "Back to search" }).click();
  await expect(page.getByTestId("date")).toHaveValue("");
});

test("F-06 defective: lexicographic price sort", async ({ page }) => {
  await page.goto("/results?sort=price");
  await expect(page.getByTestId("rooms").locator("li").first()).toContainText("Harbour View");
});

test("N-01 defective: image request 404s", async ({ page }) => {
  const response = page.waitForResponse((r) => r.url().includes("definitely-missing.png"));
  await page.goto("/results");
  expect((await response).status()).toBe(404);
});

test("N-02 defective: availability returns 500", async ({ page }) => {
  await page.goto("/checkout");
  const response = await page.waitForResponse((r) => r.url().includes("/api/availability"));
  expect(response.status()).toBe(500);
  await expect(page.getByTestId("availability")).toHaveText("availability unknown");
});

test("N-03 defective: uncaught exception on confirmation", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/confirmation?name=Ada");
  await expect
    .poll(() => errors.length, { timeout: 5000 })
    .toBeGreaterThan(0);
});

test("N-04 defective: profile returns 401 after refresh", async ({ page }) => {
  await page.goto("/account");
  await expect(page.getByTestId("profile-error")).toContainText("UnauthorizedError");
});

test("V-01 defective: empty guest name submits", async ({ page }) => {
  await page.goto("/checkout");
  await expect(page.getByTestId("availability")).not.toHaveText("checking…");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.waitForURL("**/confirmation**");
  expect(page.url()).toContain("/confirmation");
});

test("V-02 defective: invalid date range submits", async ({ page }) => {
  await page.goto("/checkout");
  await expect(page.getByTestId("availability")).not.toHaveText("checking…");
  await page.getByLabel("Check-out").fill("2026-12-10");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.waitForURL("**/confirmation**");
  expect(page.url()).toContain("/confirmation");
});

test("V-03 defective: empty state is blank", async ({ page }) => {
  await page.goto("/results?empty=1");
  await expect(page.getByText("No stays match your filters.")).toHaveCount(0);
});

test("V-04 defective: submit enabled while pending", async ({ page }) => {
  await page.goto("/checkout");
  await expect(page.getByTestId("availability")).not.toHaveText("checking…");
  await page.getByLabel("Guest name").fill("Ada Lovelace");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("button", { name: "Continue" })).toBeEnabled();
});

test("V-05 defective: raw exception text shown", async ({ page }) => {
  await page.goto("/account?fail=1");
  await expect(page.getByTestId("profile-error")).toContainText("Traceback");
});
