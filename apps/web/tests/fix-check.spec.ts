import { test, expect } from "@playwright/test";

import { FINDING_CONFIRMED, RUN_COMPLETED } from "./fixtures";

function comparisonPayload(decision: string, passAll: boolean) {
  const rule = {
    id: "checkout-fare",
    kind: "QUANTITY_UNIT_FARE",
    version: "1",
  };
  const cases = ["1", "2", "3", "4"].map((quantity) => {
    const expected = `${Number(quantity) * 120}.00`;
    const passed = {
      status: "passed",
      measurement: {
        kind: "NUMERIC_EQUALS",
        target: "#total",
        expected,
        actual: expected,
        outcome: "MET",
      },
    };
    const failed = {
      status: "assertion_failed",
      measurement: {
        kind: "NUMERIC_EQUALS",
        target: "#total",
        expected,
        actual: "120.00",
        outcome: "VIOLATED",
      },
    };
    return {
      case_id: `checkout-fare:q=${quantity}`,
      quantity,
      expected,
      test_sha256: "b".repeat(64),
      evidence_ids: [`measurement:q${quantity}`],
      attempts: {
        candidate: passAll || quantity !== "4" ? [passed, passed] : [failed, failed],
        reference: [passed, passed],
      },
    };
  });
  return {
    id: "99999999-9999-4999-8999-999999999999",
    run_id: RUN_COMPLETED,
    original_report_id: null,
    parent_comparison_id: null,
    version: 2,
    decision,
    payload: {
      version: 1,
      rule,
      candidate_build: { id: "c1", target_url: "http://localhost:3011" },
      reference_build: { id: "r1", target_url: "http://localhost:3012" },
      environment: { browser: "chromium" },
      required_case_ids: ["1", "2", "3", "4"].map((q) => `checkout-fare:q=${q}`),
      cases,
      decision,
    },
    created_at: "2026-12-20T00:00:00Z",
  };
}

test("finding page shows check-a-fix workflow and persisted comparison", async ({ page }) => {
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_CONFIRMED}`);
  await expect(page.getByRole("heading", { name: "Check a fix" })).toBeVisible();
  await expect(page.getByLabel("Reviewed rule")).toHaveValue("checkout-fare");
  await expect(page.getByText("1 seats — expected 120.00")).toBeVisible();
  await expect(page.getByText("4 seats — expected 480.00")).toBeVisible();
  await expect(
    page.getByText("The reported case passed. 4 seats still cost 120.00 instead of 480.00.")
  ).toBeVisible();
  await expect(page.getByText(/Coverage: 4 \/ 4 required cases executed/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Rerun check" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Download comparison JSON" })).toBeVisible();
  await expect(page.getByText("Raw comparison JSON")).toBeVisible();
  const candidateOptions = await page
    .getByLabel("Candidate build")
    .locator("option")
    .allTextContents();
  expect(candidateOptions).toContain("http://localhost:3011");
  expect(candidateOptions).not.toContain("http://expired.example");
});

test("start comparison sends reviewed rule identity and renders persisted response", async ({
  page,
}) => {
  let posted: Record<string, unknown> | undefined;
  await page.route("**/api/findings/*/fix-comparisons", async (route) => {
    posted = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify(comparisonPayload("CLEAN", true)),
    });
  });
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_CONFIRMED}`);
  await page.getByRole("button", { name: "Start comparison" }).click();
  await expect(page.getByText("All required cases passed on both builds.")).toBeVisible();
  const body = posted as Record<string, unknown> | undefined;
  expect(body).toBeTruthy();
  expect(body?.rule_id).toBe("checkout-fare");
  expect(body?.candidate_target_id).toBeTruthy();
  expect(body?.reference_target_id).toBeTruthy();
  expect(body?.candidate_target_id).not.toBe(body?.reference_target_id);
});

test("missing reviewed rule shows advisory state and prevents launch", async ({ page }) => {
  await page.route("**/api/runs/*/approved-rules", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: "[]",
    });
  });
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_CONFIRMED}`);
  await expect(
    page.getByText(
      "No reviewed rule is configured for this run. Fix comparison is advisory only and cannot block a release."
    )
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Start comparison" })).toHaveCount(0);
});

test("check-a-fix workflow is usable at 768px and keyboard focusable", async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 1024 });
  await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_CONFIRMED}`);
  await expect(page.getByRole("heading", { name: "Check a fix" })).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth
  );
  expect(overflow).toBe(false);
  await page.getByLabel("Reviewed rule").focus();
  await expect(page.getByLabel("Reviewed rule")).toBeFocused();
});
