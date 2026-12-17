import { test, expect } from "@playwright/test";

test("reset controls require the verifier token", async ({ request }) => {
  const response = await request.post("/__test__/reset");
  expect(response.status()).toBe(403);
});

test("defect manifest is not served to the browser", async ({ request }) => {
  const response = await request.get("/lib/defects.json");
  expect(response.status()).toBe(404);
});

test("discovery pages do not expose defect hints", async ({ page }) => {
  const response = await page.goto("/checkout");
  const body = await response?.text();
  expect(body).not.toContain("total is not recomputed");
  expect(body).not.toContain("empty guest name submits");
});
