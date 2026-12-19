# Verification soundness update — 2026-12-20

This record covers the fixes made after controlled Chromium checks showed that
"assertion failed twice" could confirm an invalid expectation, a missing target,
or an unsupported assertion kind.

## Decisions now enforced

| Input after selecting two seats | Stale page | Correct page | Sentinel decision |
|---|---|---|---|
| Approved expectation `240.00` at `#total` | Confirmed observation (`120.00`) | Not reproduced (`240.00`) | Met on correct page |
| Invented expectation `999.00` (rule says `240.00`) | Expectation rejected | Expectation rejected | `INCONCLUSIVE`, not release-eligible |
| Missing target `#missing` | Inconclusive | Inconclusive | `NOT_EVALUABLE` → `INCONCLUSIVE` |
| Unsupported `HTTP_STATUS` | Inconclusive | Inconclusive | `NOT_EVALUABLE` → `INCONCLUSIVE` |
| Unsupported `CONSOLE_ERROR` | Inconclusive | Inconclusive | `NOT_EVALUABLE` → `INCONCLUSIVE` |
| Unsupported `RESPONSE_BODY_CONTAINS` | Inconclusive | Inconclusive | `NOT_EVALUABLE` → `INCONCLUSIVE` |

Numeric expectations use exact decimal comparison (`NUMERIC_EQUALS`), so
`1240.00` does not match `240.00`.

## Implemented changes

- `services/agent/verifier/assertions.py`: structured `MET` / `VIOLATED` /
  `NOT_EVALUABLE` / `EXECUTION_FAILED` evaluation; missing target, page not
  ready, and unsupported kinds never become reproduced defects.
- `services/agent/verifier/expectations.py`: reviewed expectation rules are
  loaded from the run policy snapshot (`budget.approved_rules`); a model-invented
  expectation that conflicts with a rule is rejected.
- `services/agent/verifier/worker.py`: validates trace shape and supported
  actions, checks reset success and preconditions, persists measured/expected
  values, expectation check, reset status, errors, timestamps and URL in
  `verification_attempts.assertion_results`, and reuses stored attempts on
  redelivery.
- `services/agent/browser/playwright_context.py`: returns the locator that
  actually succeeded; checks reset acknowledgement; supports browser `back`.
- `services/agent/browser/trace.py` and `runtime/context.py`: record the
  resolved locator and only successful actions in the replayable trace.
- `services/api/services/regression.py`: origin-relative navigation, resolved
  locator use, `NUMERIC_EQUALS`, `URL_PATH_EQUALS`, `back`, and rejection of
  missing/empty/unsupported traces or assertions.
- `services/api/routes/findings.py`: rejects missing, withheld, corrupt,
  hash-mismatched or unsupported traces/assertions with 422/409; exposes
  expectation provenance and verification reason.
- `services/agent/verifier/evidence.py` and worker: artifact readability and
  SHA-256 verification; release eligibility requires `VALIDATED` expectation.
- `scripts/gate_report.py`: exit `0` clean complete run, `1` validated blocker,
  `2` no trustworthy decision; validates schema, completion, required agent
  coverage, target/build identity and expectation consistency.
- `scripts/compare_builds.py`: runs one unchanged Playwright test file against
  candidate and reference builds (same SHA-256, only `baseURL` changes), two
  attempts each with retries disabled; classifies `REGRESSION`, `FIX_VERIFIED`,
  `BOTH_FAIL`, `BOTH_PASS`, `INCONCLUSIVE`.
- UI: finding detail shows expectation provenance, rejection banner, detailed
  per-attempt measured/expected values, evidence hashes and regression export.

## Verification executed locally

- `python -m pytest -q` (with local Postgres, Redis 6 fallback and local S3
  stub): **241 passed, 5 skipped**.
- `npx --no-install playwright test` in `apps/web`: **20 passed** (19 plus the
  rejected-expectation UI case; product spec rerun **7 passed** after a strict
  locator fix).
- `python -m ruff check services tests scripts`: clean.
- `npx --no-install tsc --noEmit`: clean.
- Generated-test round trip against synthetic broken/fixed pages: same test
  SHA-256, broken build `assertion_failed` twice, fixed build `passed` twice,
  decision `REGRESSION` when candidate=broken/reference=fixed (reverse gives
  `FIX_VERIFIED`).

## Not yet executed

- Full Docker Compose boundary gates (host disk remains ~1.05 GiB vs 15 GiB
  prerequisite).
- Livraah historical pilot (Livraah web checkout with commits `52b5667c` /
  `3576a33b` is not present in this workspace; no Livraah files were changed).
- Formal live qualification batch (G6–G9) and independent adjudication.
