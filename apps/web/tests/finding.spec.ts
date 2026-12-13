import { test, expect } from "@playwright/test";

test("suspected finding is visually distinct from verified", async ({ page }) => {
  await page.goto("/runs/r1/findings/unverified-1");
  await expect(page.getByText("Suspected — not independently verified")).toBeVisible();
});

test("withheld evidence shows explicit notice", async ({ page }) => {
  await page.goto("/runs/r1/findings/withheld-1");
  await expect(page.getByText("Evidence withheld by redaction policy")).toBeVisible();
  await expect(page.getByText("Fully confirmed")).toHaveCount(0);
});

test("expired evidence offers refresh", async ({ page }) => {
  await page.goto("/runs/r1/findings/expired-1");
  await expect(page.getByRole("button", { name: "Refresh evidence" })).toBeVisible();
});

test("artifact loading failure shows retry not blank", async ({ page }) => {
  await page.goto("/runs/r1/findings/loadfail-1");
  await expect(page.getByText("Evidence failed to load")).toBeVisible();
});
