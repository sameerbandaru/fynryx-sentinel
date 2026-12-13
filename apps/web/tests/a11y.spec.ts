import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("app shell has no serious a11y violations", async ({ page }) => {
  await page.goto("/runs");
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa"])
    .analyze();
  expect(results.violations.filter((violation) => violation.impact === "serious")).toEqual(
    []
  );
});
