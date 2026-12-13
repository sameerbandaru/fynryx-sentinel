import { test, expect } from "@playwright/test";

test("clean booking flow completes", async ({ page }) => {
  await page.goto("/search");
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByRole("button", { name: "Book" }).first().click();
  await page.getByLabel("Guest name").fill("Ada Lovelace");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Booking confirmed" })).toBeVisible();
});
