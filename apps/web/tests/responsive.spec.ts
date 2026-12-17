import { test, expect } from "@playwright/test";

import { FINDING_CONFIRMED, RUN_COMPLETED } from "./fixtures";

for (const viewport of [
  { width: 1440, height: 900 },
  { width: 768, height: 1024 },
]) {
  test(`finding page usable at ${viewport.width}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto(`/runs/${RUN_COMPLETED}/findings/${FINDING_CONFIRMED}`);
    await expect(page.getByText("Fully confirmed")).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(overflow).toBe(false);
  });
}
