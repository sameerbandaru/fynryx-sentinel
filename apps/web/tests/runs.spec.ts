import { test, expect } from "@playwright/test";

import { RUN_CANCELLED, RUN_COMPLETED } from "./fixtures";

test("run creation rejects unauthorized target", async ({ page }) => {
  await page.goto("/runs/new");
  await page.getByLabel("Target URL").fill("https://evil.example");
  await page.getByLabel("Objective").fill("find defects");
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page.getByText("Target is not authorized")).toBeVisible();
});

test("cancelled run shows termination reason and preserved results", async ({ page }) => {
  await page.goto(`/runs/${RUN_CANCELLED}`);
  await expect(page.getByText("Cancelled", { exact: true })).toBeVisible();
  await expect(page.getByText("Partial results preserved")).toBeVisible();
  await expect(page.getByText("Completed audit")).toHaveCount(0);
});

test("completed run shows live findings list", async ({ page }) => {
  await page.goto(`/runs/${RUN_COMPLETED}`);
  await expect(page.getByText("Completed", { exact: true })).toBeVisible();
  await expect(page.getByText("Audit complete.")).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Total is not recomputed after seat count changes" })
  ).toBeVisible();
});

test("creates a run through the live API and can cancel it to terminal", async ({
  page,
}) => {
  await page.goto("/runs/new");
  await page.getByLabel("Target URL").fill("http://demo-booking/search");
  await page.getByLabel("Objective").fill("live run creation");
  await page.getByRole("button", { name: "Start run" }).click();
  const status = page.getByRole("status");
  await expect(status).toContainText("Run created");
  const link = status.getByRole("link");
  const runId = (await link.getAttribute("href"))?.split("/").pop();
  expect(runId).toBeTruthy();

  await page.goto("/runs");
  await expect(page.getByRole("link", { name: runId as string })).toBeVisible();

  await page.goto(`/runs/${runId}`);
  await expect(page.getByText("Queued", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Cancel run" }).click();
  await expect(page.getByText("Cancelled", { exact: true })).toBeVisible();
  await expect(page.getByText("Partial results preserved")).toBeVisible();
});
