import { test, expect } from "@playwright/test";

test("run creation rejects unauthorized target", async ({ page }) => {
  await page.goto("/runs/new");
  await page.getByLabel("Target URL").fill("https://evil.example");
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page.getByText("Target is not authorized")).toBeVisible();
});

test("cancelled run shows termination reason and preserved results", async ({ page }) => {
  await page.goto("/runs/cancelled-run");
  await expect(page.getByText("Cancelled", { exact: true })).toBeVisible();
  await expect(page.getByText("Partial results preserved")).toBeVisible();
  await expect(page.getByText("Completed audit")).toHaveCount(0);
});
