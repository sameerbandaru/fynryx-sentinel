import { test, expect } from "@playwright/test";

import { FINDING_REJECTED, FINDING_WITHHELD, RUN_COMPLETED } from "./fixtures";

test("login page rejects bad credentials and signs in with seeded user", async ({
  page,
  context,
}) => {
  await context.clearCookies();
  await page.goto("/login");
  await page.getByLabel("Email").fill("a@fynryx.dev");
  await page.getByLabel("Password").fill("wrong");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator("p[role=alert]")).toHaveText("Invalid email or password");

  await page.getByLabel("Password").fill("secret");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/runs$/);
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
});

test("targets page lists authorized targets read-only", async ({ page }) => {
  await page.goto("/targets");
  await expect(page.getByRole("heading", { name: "Authorized targets" })).toBeVisible();
  await expect(page.getByText("http://demo-booking%")).toBeVisible();
  await expect(page.getByText("Active", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("SAFE_TEST").first()).toBeVisible();
});

test("settings page shows server-side budgets and inference config", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Budgets" })).toBeVisible();
  await expect(page.getByText("Daily budget")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Inference" })).toBeVisible();
  await expect(page.getByText("Provider configured")).toBeVisible();
});

test("new run supports mode and budget and reports them on the run", async ({ page }) => {
  await page.goto("/runs/new");
  await page.getByLabel("Target URL").fill("http://demo-booking/search");
  await page.getByLabel("Objective").fill("mode and budget run");
  await page.getByLabel("Mode").selectOption("OBSERVE");
  await page.getByLabel("Budget (micro-units)").fill("150");
  await page.getByRole("button", { name: "Start run" }).click();
  const status = page.getByRole("status");
  await expect(status).toContainText("Run created");
  const link = status.getByRole("link");
  const runId = (await link.getAttribute("href"))?.split("/").pop();
  expect(runId).toBeTruthy();

  await page.goto(`/runs/${runId}`);
  await expect(page.getByText("OBSERVE", { exact: true })).toBeVisible();
  await expect(page.getByText("0 / 150 units")).toBeVisible();
});

test("run detail shows journeys, export links, and verification filter", async ({ page }) => {
  await page.goto(`/runs/${RUN_COMPLETED}`);
  await expect(page.getByRole("heading", { name: "Journeys" })).toBeVisible();
  await expect(page.getByText("/search → /results → /checkout")).toBeVisible();
  await expect(page.getByRole("link", { name: "Export report (Markdown)" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Export report (JSON)" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Export report (SARIF)" })).toBeVisible();

  const confirmed = page.getByRole("link", {
    name: "Total is not recomputed after seat count changes",
  });
  await expect(confirmed).toBeVisible();
  await page.getByLabel("Filter by verification status").selectOption("UNVERIFIED");
  await expect(confirmed).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Promo code does not reduce the total" })).toBeVisible();
});

test("confirmed finding with incomplete evidence is labelled distinctly", async ({ page }) => {
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_WITHHELD}`);
  await expect(page.getByText("Confirmed — evidence incomplete")).toBeVisible();
  await expect(page.getByText("Fully confirmed")).toHaveCount(0);
});

test("rejected invented expectation cannot authorize a blocker", async ({ page }) => {
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_REJECTED}`);
  await expect(
    page.getByText("Expectation rejected — cannot authorize a blocker")
  ).toBeVisible();
  await expect(page.getByText("REJECTED", { exact: true })).toBeVisible();
  await expect(page.getByText("Fully confirmed")).toHaveCount(0);
});
