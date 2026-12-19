# Real demo-booking broken vs fixed comparison — 2026-12-20

Generated one Playwright test from a verified F-01 finding and ran the exact same
file bytes against two isolated demo-booking previews:

- Candidate (defective mode): `http://localhost:3011`
- Reference (clean mode): `http://localhost:3012`
- Attempts per build: 2
- Retries: 0
- Test file SHA-256: `745c92cab098d8d190607cff69426fba1ee13611c34850e92071738dcdc14135`
- File unchanged across both builds: `true`

The generated test is committed at `docs/demo/example-regression.spec.ts`:

```ts
test("Checkout total does not recompute when seat count changes", async ({ page }) => {
  await page.goto("/checkout");
  await page.getByRole("combobox", { name: "Seats", exact: true }).selectOption("3");
  await expect(page.locator("#total")).toHaveText("360.00");
});
```

## Result

| Build | Attempt 1 | Attempt 2 |
|---|---|---|
| Defective candidate | `assertion_failed` — expected `"360.00"`, received `"120.00"` | `assertion_failed` — expected `"360.00"`, received `"120.00"` |
| Clean reference | `passed` | `passed` |

Decision: **`REGRESSION`** (candidate fails the intended assertion; reference
passes the same bytes unchanged).

Command used:

```bash
python scripts/compare_builds.py \
  --test sentinel-demo-f01.spec.ts \
  --candidate http://localhost:3011 \
  --reference http://localhost:3012 \
  --attempts 2
```

Note: the two demo previews were run from separate copies of the demo app
because a single Next.js `.next` directory cannot safely serve both
`NEXT_PUBLIC_DEMO_MODE=defective` and `NEXT_PUBLIC_DEMO_MODE=clean` at once.
