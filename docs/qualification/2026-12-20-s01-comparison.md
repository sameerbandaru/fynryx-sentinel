# S01 comparison evidence — 2026-12-20

Ticket: **S01 — Make the comparison verdict defensible**

Baseline: `45c233e`

## Artifact

- Exact test file: `docs/demo/example-regression-v2.spec.ts`
- Canonical bytes: UTF-8 with LF line endings
- SHA-256: `4d76caad5a232b0f057fe6d8989c84f08da2a2859043bc5f32ea9395bdc08669`
- The digest is computed from canonical LF bytes, so a CRLF Windows checkout and
  an LF Git checkout produce the same digest.
- The older evidence in `docs/qualification/2026-12-20-build-comparison.md` and
  `docs/demo/example-regression.spec.ts` is preserved unchanged.

## Failing-before / passing-after

Same test bytes, same SHA-256, two attempts per build, retries disabled:

| Direction | Candidate | Reference | Result |
|---|---|---|---|
| Forward | defective preview (3011) | clean preview (3012) | `REGRESSION` — candidate `assertion_failed` twice (`120.00` vs expected `360.00`); reference `passed` twice |
| Reverse | clean preview (3012) | defective preview (3011) | `FIX_VERIFIED` — candidate `passed` twice; reference `assertion_failed` twice |

Machine-readable sanitized output:
`docs/qualification/2026-12-20-s01-comparison.json`

## How to rerun

Run separate isolated copies of the demo app so each has its own `.next`
directory (one `NEXT_PUBLIC_DEMO_MODE=defective` on 3011, one
`NEXT_PUBLIC_DEMO_MODE=clean` on 3012), then:

```bash
python scripts/compare_builds.py \
  --test docs/demo/example-regression-v2.spec.ts \
  --candidate http://localhost:3011 \
  --reference http://localhost:3012 \
  --attempts 2
```

Expected output:

```text
decision: REGRESSION sha256=4d76caad5a232b0f057fe6d8989c84f08da2a2859043bc5f32ea9395bdc08669
```

## What changed in S01

- `scripts/compare_builds.py`
  - Requires exactly one Playwright test result per attempt (mixed/multiple/zero
    results are errors).
  - Reads structured measurement JSON written by the generated test via
    `SENTINEL_MEASUREMENT_PATH`.
  - Accepts `assertion_failed` only when the measurement matches the exact
    generated assertion marker (`// SENTINEL_ASSERTION: {...}`) and reports
    `VIOLATED`.
  - Treats missing targets, loading failures, unrelated assertions, process
    errors, ambiguous numeric values, mismatched measurements and mixed results
    as inconclusive.
  - Runs canonical LF bytes and reports both canonical `test_sha256` and raw
    `source_file_sha256`; CRLF/LF checkout differences do not change the digest.
- `services/api/services/regression.py`
  - Embeds the exact generated assertion marker and a canonical artifact digest.
  - Emits structured measurement records from the generated Playwright test.
  - Uses verifier-aligned exact decimal comparison (`parseDecimal`) and URL
    pathname comparison (ignoring query strings), rather than `toHaveText` /
    `toHaveURL` text/full-URL matching.
  - `GET /findings/{id}/regression` returns canonical LF UTF-8 bytes with
    `X-Sentinel-Artifact-Sha256`.
- Tests added:
  - `tests/ops/test_compare_builds.py`: unit cases plus real Chromium cases for
    missing selector → inconclusive, measured `120` vs `360` → valid failure,
    `360` vs `360.00` equality, `1360` vs `360` inequality, URL path equality
    with query strings, both directions of F-01 with one stable digest, and
    CRLF/LF canonical digest equivalence.
  - `services/api/tests/test_regression_api.py`: exact marker, LF bytes, digest
    header, numeric/path semantics, rejection cases.

## Verification output (local, 2026-12-20)

- `python -m pytest tests/ops/test_compare_builds.py -q` → **10 passed** (113.44s),
  including real Chromium cases.
- `python -m pytest services/api/tests/test_regression_api.py -q` → **5 passed**.
- `python -m pytest -q` → **249 passed, 5 skipped, 1 failed**; the one failure
  was `tests/e2e/test_vertical_slice.py` because the local S3 stub was not
  running during that invocation. Re-running that test with the stub running:
  **1 passed** (44.05s).
- `python -m ruff check services tests scripts` → clean.
- `npx --no-install tsc --noEmit` (apps/web) → clean.
- Real F-01 comparison both directions:
  - forward `REGRESSION`, reverse `FIX_VERIFIED`
  - stable canonical digest
    `4d76caad5a232b0f057fe6d8989c84f08da2a2859043bc5f32ea9395bdc08669`.
