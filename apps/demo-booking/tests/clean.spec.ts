import { test, expect } from "@playwright/test";

test("F-01 clean: total recomputes with seats", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByLabel("Seats").selectOption("3");
  await expect(page.getByTestId("total")).toHaveText("360.00");
});

test("F-02 clean: end date is inclusive", async ({ page }) => {
  await page.goto("/results?date=2026-12-18&end=2026-12-20");
  await expect(page.getByTestId("nights").locator("li")).toHaveCount(3);
});

test("F-03 clean: promo reduces total", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByLabel("Promo code").fill("SAVE10");
  await page.getByRole("button", { name: "Apply promo" }).click();
  await expect(page.getByTestId("total")).toHaveText("108.00");
});

test("F-04 clean: confirmation echoes guest name", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByLabel("Guest name").fill("Ada Lovelace");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.waitForURL("**/confirmation**");
  await expect(page.getByTestId("guest")).toHaveText("Ada Lovelace");
});

test("F-05 clean: filters persist on return", async ({ page }) => {
  await page.goto("/search?date=2026-12-20");
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByRole("button", { name: "Back to search" }).click();
  await expect(page.getByTestId("date")).toHaveValue("2026-12-20");
});

test("F-06 clean: numeric price sort", async ({ page }) => {
  await page.goto("/results?sort=price");
  await expect(page.getByTestId("rooms").locator("li").first()).toContainText("Attic Room");
});

test("N-01 clean: room image loads", async ({ page }) => {
  const response = page.waitForResponse((r) => r.url().includes("room.png"));
  await page.goto("/results");
  expect((await response).status()).toBe(200);
});

test("N-02 clean: availability returns 200", async ({ page }) => {
  await page.goto("/checkout");
  const response = await page.waitForResponse((r) => r.url().includes("/api/availability"));
  expect(response.status()).toBe(200);
  await expect(page.getByTestId("availability")).toHaveText("3 rooms available");
});

test("N-03 clean: no uncaught exception on confirmation", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/confirmation?name=Ada");
  await page.waitForTimeout(400);
  expect(errors).toEqual([]);
});

test("N-04 clean: profile loads after refresh", async ({ page }) => {
  await page.goto("/account");
  await expect(page.getByTestId("profile")).toHaveText("Ada Lovelace");
});

test("V-01 clean: empty guest name is rejected", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Please enter a guest name.")).toBeVisible();
  expect(page.url()).toContain("/checkout");
});

test("V-02 clean: invalid date range is rejected", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByLabel("Guest name").fill("Ada Lovelace");
  await page.getByLabel("Check-out").fill("2026-12-10");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Check-out must be after check-in.")).toBeVisible();
  expect(page.url()).toContain("/checkout");
});

test("V-03 clean: empty state explains no results", async ({ page }) => {
  await page.goto("/results?empty=1");
  await expect(page.getByText("No stays match your filters.")).toBeVisible();
});

test("V-04 clean: submit disabled while pending", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByLabel("Guest name").fill("Ada Lovelace");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("button", { name: "Continue" })).toBeDisabled();
});

test("V-05 clean: friendly error message", async ({ page }) => {
  await page.goto("/account?fail=1");
  await expect(page.getByTestId("profile-error")).toHaveText(
    "We couldn't load your profile. Please try again."
  );
});
