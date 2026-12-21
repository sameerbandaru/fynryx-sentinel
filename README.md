# Fynryx Sentinel — Autonomous Release Intelligence

**Can this change ship?**

For release engineers who distrust AI bug reports, Sentinel replays findings twice and exports
a Playwright test to check the fix.

Sentinel is an autonomous application-testing system with an independent, deterministic
verification layer. Browser agents explore an authorized web app and propose candidate defects.
A separate verifier then:

1. checks the expectation against an **approved rule** (a model-invented expectation cannot
   block a release),
2. replays the recorded trace **twice in fresh browser contexts**,
3. distinguishes a real violation from an unevaluable/missing/unsupported assertion,
4. persists the measured value, expected value, expectation source, and failure reason,
5. exports one unchanged Playwright test that can run against both the candidate and reference
   builds.

> **AI discovers the defect. Sentinel proves the regression, verifies the fix, and leaves
> behind a permanent test.**

## What makes Sentinel different

| Regular AI browser agent | Fynryx Sentinel |
|---|---|
| Model says "this looks broken" | Model proposes a candidate + observable assertion |
| Any model expectation can become a "bug" | Only a reviewed rule / approved expectation source can authorize a release blocker |
| Single run, hard to trust | Two independent fresh-context replays with measured values persisted |
| Missing selector / unsupported check looks like a bug | Explicit `NOT_EVALUABLE` / `EXECUTION_FAILED` → `INCONCLUSIVE` |
| Screenshot or chat transcript | Private evidence artifacts with SHA-256 hashes and readability checks |
| "Here's a bug report" | Expected vs actual, reproduction steps, both attempts, evidence completeness, release eligibility |
| Dead-end finding | One unchanged **Playwright regression test** generated from the verified trace |
| Demo-only output | JSON / Markdown / **SARIF 2.1.0** exports + CI release gate with exit codes `0` / `1` / `2` |
| Tracker and PR dead ends | Validated blockers sync idempotently to self-hosted **Plane**; `gh`-based PR selection, PR comments, commit statuses and Check Run annotations |
| Single-machine browser capacity | Optional **Anchor Browser** cloud provider creates one isolated session per context, with local Playwright/CDP as the deterministic default |
| No safety model | SSRF/network policy, prompt-injection framing, redaction, fenced leases, budget accounting |

### The verification matrix

Every candidate is replayed twice. The verifier does not use model judgment to confirm a finding:

| Attempt 1 | Attempt 2 | Result |
|---|---|---|
| Reproduced | Reproduced | `CONFIRMED` |
| Reproduced / Not reproduced (either order) | | `INTERMITTENT` |
| Not reproduced | Not reproduced | `UNVERIFIED` |
| Any execution failure / not evaluable | | `INCONCLUSIVE` |

A finding is shown as a **fully confirmed defect** only when:
- verification is `CONFIRMED`,
- evidence is `COMPLETE` and readable with valid hashes,
- the expectation source is `VALIDATED`,
- and, for benchmark runs, adjudication is valid.

An intentionally wrong expectation such as `999.00` when the approved rule says `240.00` is
**rejected** (`INCONCLUSIVE`, `expectation_status=REJECTED`) even if both replays disagree with it.

## How expectation validation works

Run creation can attach reviewed rules to the run policy snapshot; the model never sees or
controls them:

```json
{
  "target_url": "http://localhost:3011/checkout",
  "objective": "check whether changing the seat count updates the checkout total",
  "approved_rules": [
    {
      "id": "checkout-total-2-seats",
      "kind": "NUMERIC_EQUALS",
      "target": "#total",
      "expected": "240.00",
      "source": "docs/rules/checkout-pricing.md",
      "version": "1"
    }
  ]
}
```

Supported deterministic assertion kinds are `TEXT_CONTAINS`, `NUMERIC_EQUALS`,
`ELEMENT_PRESENT`, and `ELEMENT_ABSENT`. Numeric checks compare exact decimal values, so
`1240.00` does not match `240.00`. Unsupported kinds are rejected rather than turned into
false confirmations.

## Broken vs fixed build comparison

`scripts/compare_builds.py` runs **one unchanged Playwright test file** against a candidate and a
reference build. The file bytes and SHA-256 stay identical; only Playwright `baseURL` changes.
Each build is run twice with retries disabled.

```bash
python scripts/compare_builds.py \
  --test sentinel-finding.spec.ts \
  --candidate http://localhost:3011 \
  --reference http://localhost:3012 \
  --attempts 2 \
  --out comparison.json
```

Decisions: `REGRESSION`, `FIX_VERIFIED`, `BOTH_FAIL`, `BOTH_PASS`, `INCONCLUSIVE`. A setup error,
timeout, missing selector, or execution error never counts as proof.

## Architecture

```mermaid
flowchart LR
    Web[Next.js web app] --> API[FastAPI API]
    API --> PG[(PostgreSQL)]
    API -->|outbox| Redis[(Redis)]
    Redis --> Orch[Orchestrator]
    Orch -->|jobs| Agent[Agent workers]
    Agent -->|Playwright + inference| Target[Authorized target]
    Agent -->|evidence| MinIO[(MinIO / S3)]
    Agent -->|candidate traces| Verifier[Independent verifier]
    Verifier -->|rules + 2x replay| Target
    Verifier --> PG
    Orch --> Reports[Report finalizer]
    Reports --> PG
    API -->|JSON / Markdown / SARIF / regression test| Consumer[Release engineer / CI]
```

**Components**

- `apps/web` — Next.js 15 authenticated app: sign-in, runs, live progress, findings, evidence
  viewer, expectation provenance, targets, settings, report exports.
- `services/api` — FastAPI: auth/CSRF/session revocation, run admission control, approved rules,
  findings, progress, reports (JSON/Markdown/SARIF), regression-test export, signed artifact
  access.
- `services/orchestrator` — Durable outbox publisher, dispatcher, supervisor, fenced leases,
  budget accounting, verification dispatch, state machine, report finalizer.
- `services/agent` — Explorer + Functional agents, Playwright browser layer, SSRF/network policy,
  policy gate, redaction, deterministic verifier, FIFO worker.
- `apps/demo-booking` — Seeded benchmark app with 15 planted defects and `clean` / `defective`
  modes, deterministic reset, and isolation tests.
- `benchmarks` — Harness, metrics, adjudication, qualification logic.
- `packages/contracts` — Versioned JSON Schema + generated Python/TypeScript contracts.
- `packages/runtime` — Shared messaging, leases, outbox, structured logging.

## Proof-carrying outputs

From a verified finding, Sentinel produces:

1. **Evidence bundle** — masked screenshot, replayable action trace, action log; every artifact
   has a SHA-256 hash, size, policy version, redaction status, readability check, and hash check.
2. **Verification record** — both replay attempts with measured value, expected value,
   expectation check, reset status, error/reason, timestamps, and URL.
3. **Exports** — immutable report snapshot as JSON, Markdown, and SARIF 2.1.0.
4. **Regression test** — `GET /findings/{id}/regression` returns a standalone Playwright
   TypeScript test using origin-relative navigation. Missing, empty, withheld, corrupt, or
   unsupported traces/assertions are rejected with HTTP 422/409.
5. **CI gate** — `python scripts/gate_report.py report.json`:
   - `0` — complete run with required coverage and no validated blocker,
   - `1` — validated, release-eligible defect,
   - `2` — no trustworthy decision (invalid input, partial/failed run, missing coverage,
     mismatched target/build, or inconsistent expectation evidence).
6. **Workflow integrations** — validated blockers can be synced idempotently to a
   self-hosted Plane project, and gate/PR results can be published to GitHub via the
   authenticated `gh` CLI (PR comment, commit status, Check Run annotations). See
   [Plane and GitHub integrations](docs/integrations.md).

## Verified broken vs fixed round trip (real demo-booking previews)

The generated test at `docs/demo/example-regression.spec.ts` was run unchanged
(SHA-256 `745c92cab098d8d190607cff69426fba1ee13611c34850e92071738dcdc14135`)
against two isolated demo-booking previews, twice each with retries disabled:

| Build | Attempt 1 | Attempt 2 |
|---|---|---|
| Defective candidate | `assertion_failed` (expected `360.00`, received `120.00`) | `assertion_failed` (same) |
| Clean reference | `passed` | `passed` |

Decision: **`REGRESSION`**. Full record: `docs/qualification/2026-12-20-build-comparison.md`.

## UI preview (seeded interface fixtures)

> These screenshots use seeded UI-test data to exercise interface states; they are not a
> claim of autonomous discovery.

![Finding detail with verification and evidence](docs/demo/assets/04-finding-detail.png)

![Run detail](docs/demo/assets/03-run-detail.png)

## Live proof with Fireworks Nexus

The inference layer is provider-agnostic and speaks the OpenAI-compatible API. In development we
run Sentinel against **Fireworks Nexus** using `deepseek/deepseek-v4.1-flash-eco` (configured via
`INFERENCE_BASE_URL`, `INFERENCE_API_KEY`, `MODEL_EXPLORE`, `MODEL_FUNCTIONAL`, `MODEL_VERIFY`).

In a real local run against the defective demo-booking app, Sentinel navigated from search to
results to checkout, observed that the total stayed at `120.00` instead of recomputing, emitted a
candidate with an observable assertion, independently replayed the trace twice, stored evidence,
and produced a report.

Pricing is configured in budget units per 1K tokens (`PRICE_INPUT_UNITS` / `PRICE_OUTPUT_UNITS`),
with conservative prompt upper-bound reservations and daily/run spend limits.

## Quick start

### Docker Compose (full stack)

```bash
cp .env.example .env   # fill in every CHANGE_ME value
docker compose up --build
```

Services: `api`, `orchestrator`, `agent`, `browser` (hardened CDP container), `web`,
`demo-booking`, `postgres`, `redis`, `minio`, `proxy` (Caddy).

### Local development

```bash
python -m pytest -q
cd apps/web && npx --no-install tsc --noEmit
cd apps/web && npx --no-install playwright test
```

Seed the private MVP:

```bash
python scripts/seed.py
```

## Repository layout

```
apps/web             Next.js authenticated application
apps/demo-booking    Seeded benchmark application (clean / defective modes)
services/api         FastAPI service
services/orchestrator Reliability core and worker
services/agent       Agent runtime, browser layer, verifier
packages/contracts   Versioned JSON Schema and generated types
packages/runtime     Shared messaging, leases, outbox, logging
benchmarks           Benchmark harness, metrics, adjudication
scripts              Seed, preflight, OpenAPI export, release gate, build comparison,
                     Plane sync, GitHub PR/gate publishing via gh
tests                Cross-service security, reliability, ops, deploy, e2e tests
docs                 Design spec, plans, audits, qualification evidence, demo assets
```

## Safety and reliability

- **Authorization first:** runs only target approved `authorized_targets` URL patterns with
  expiry/revocation checks and per-run execution mode (`OBSERVE`, `SAFE_TEST`, `SANDBOX`).
- **Untrusted page content:** prompts treat page text as data, never instructions; destructive
  routes and disallowed tools are denied before reaching the browser.
- **Network isolation:** SSRF validator + Playwright route interception; browser container runs
  non-root, read-only, capability-dropped, egress-only, and accepts CDP only with a token.
- **Evidence protection:** password fields are masked, secrets/PII are scrubbed before provider
  calls, withheld artifacts are never served, and signed URLs expire.
- **Durable execution:** PostgreSQL outbox, Redis job queue, fenced leases with attempt IDs,
  crash recovery, duplicate-delivery suppression, atomic budget reservations, and immutable
  report snapshots.

## Demo and submission material

- [Demo script and submission answers](docs/submission.md)
- [Recording checklist](docs/demo/recording-checklist.md)
- [MVP design specification](docs/superpowers/specs/2026-12-13-fynryx-sentinel-mvp-design.md)

## Status

MVP implemented end-to-end with soundness tests for unsupported assertions, invented
expectations, missing targets, reset failures, trace validation, evidence integrity, gate exit
codes, and generated-test execution against broken/fixed builds. Verified locally with
unit/integration/security/reliability suites, a deterministic vertical slice, live web e2e
tests, and a Nexus-backed live discovery run.
