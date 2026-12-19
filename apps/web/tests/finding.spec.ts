import { test, expect } from "@playwright/test";

import {
  FINDING_CONFIRMED,
  FINDING_EXPIRED,
  FINDING_LOADFAIL,
  FINDING_UNVERIFIED,
  FINDING_WITHHELD,
  RUN_COMPLETED,
} from "./fixtures";

test("suspected finding is visually distinct from verified", async ({ page }) => {
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_UNVERIFIED}`);
  await expect(page.getByText("Suspected — not independently verified")).toBeVisible();
  await expect(page.getByText("Fully confirmed")).toHaveCount(0);
});

test("withheld evidence shows explicit notice", async ({ page }) => {
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_WITHHELD}`);
  await expect(page.getByText("Evidence withheld by redaction policy")).toBeVisible();
  await expect(page.getByText("Fully confirmed")).toHaveCount(0);
});

test("expired evidence offers refresh", async ({ page }) => {
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_EXPIRED}`);
  await expect(page.getByRole("button", { name: "Refresh evidence" })).toBeVisible();
});

test("artifact loading failure shows retry not blank", async ({ page }) => {
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_LOADFAIL}`);
  await expect(page.getByText("Evidence failed to load")).toBeVisible();
});

test("verified finding shows screenshot, trace, both attempts, and export", async ({
  page,
}) => {
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_CONFIRMED}`);
  await expect(page.getByText("Fully confirmed")).toBeVisible();
  await expect(page.getByText("Attempt 1:")).toBeVisible();
  await expect(page.getByText("Attempt 2:")).toBeVisible();
  await expect(page.getByRole("img", { name: "screenshot evidence" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "trace" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Reproduction steps" })).toBeVisible();
  await expect(page.getByText("navigate", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Export report (Markdown)" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Export report (JSON)" })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Download regression test (Playwright)" })
  ).toBeVisible();
});
