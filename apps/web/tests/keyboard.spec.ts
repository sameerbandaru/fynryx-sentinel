import { test, expect } from "@playwright/test";

test("run creation is keyboard operable", async ({ page }) => {
  await page.goto("/runs/new");
  const input = page.getByLabel("Target URL");
  for (let i = 0; i < 10; i += 1) {
    await page.keyboard.press("Tab");
    if (await input.evaluate((element) => element === document.activeElement)) {
      break;
    }
  }
  await expect(input).toBeFocused();
  await page.keyboard.type("http://demo-booking/search");
  await expect(input).toHaveValue("http://demo-booking/search");
});
