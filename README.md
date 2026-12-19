# Fynryx Sentinel

**AI agents find bugs. Sentinel proves them.**

Sentinel is an autonomous application-testing system with an independent, deterministic
verification layer. Browser agents explore an authorized web app, discover candidate defects,
and emit observable assertions. A separate verifier then replays each candidate trace **twice in
fresh browser contexts** and decides the outcome without asking an LLM for an opinion. Verified
findings become proof-carrying reports, SARIF results, and runnable Playwright regression tests.

> **The core idea:** LLM agents are creative but unreliable; deterministic replay is strict but
> blind. Sentinel pairs them so an autonomous run produces evidence a release team can trust.

## What makes Sentinel different

| Regular AI browser agent | Fynryx Sentinel |
|---|---|
| Model says "this looks broken" | Model proposes a candidate + observable assertion |
| Single run, hard to trust | Two independent fresh-context replays, 9-outcome classification matrix |
| Screenshot or chat transcript | Signed/access-controlled evidence artifacts with SHA-256 hashes |
| "Here's a bug report" | Expected vs actual, reproduction steps, both attempts, evidence completeness, release eligibility |
| Dead-end finding | One-click **Playwright regression test** generated from the verified trace |
| Demo-only output | JSON / Markdown / **SARIF 2.1.0** exports + CI release gate CLI |
| No safety model | SSRF/network policy, prompt-injection framing, redaction, fenced leases, budget accounting |

### The verification matrix

Every candidate is replayed twice. The verifier does not use model judgment to confirm a finding:

| Attempt 1 | Attempt 2 | Result |
|---|---|---|
| Reproduced | Reproduced | `CONFIRMED` |
| Reproduced / Not reproduced (either order) | | `INTERMITTENT` |
| Not reproduced | Not reproduced | `UNVERIFIED` |
| Any execution failure | | `INCONCLUSIVE` |

A finding is shown as a **fully confirmed defect** only when verification is `CONFIRMED`, evidence
is `COMPLETE`, and (for benchmark runs) adjudication is valid. Everything else is labelled
honestly: `Suspected`, `Confirmed — evidence incomplete`, or `Inconclusive`.

## Screens

![Sentinel finding detail with verified evidence](docs/demo/assets/04-finding-detail.png)

*Verified finding detail: independent-replay banner, observable assertion, both verification
attempts, reproduction steps, SHA-256 evidence hashes, and Playwright regression-test export.*

![Sentinel run detail](docs/demo/assets/03-run-detail.png)

*Run detail: target, objective, budget, agent states, discovered journeys, triage filter, and
JSON / Markdown / SARIF report exports.*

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
    Verifier -->|2x replay| Target
    Verifier --> PG
    Orch --> Reports[Report finalizer]
    Reports --> PG
    API -->|JSON / Markdown / SARIF / regression test| Consumer[Release engineer / CI]
```

**Components**

- `apps/web` — Next.js 15 authenticated app: sign-in, runs, live progress, findings, evidence
  viewer, targets, settings, report exports.
- `services/api` — FastAPI: auth/CSRF/session revocation, run admission control, findings,
  progress, reports (JSON/Markdown/SARIF), regression-test export, signed artifact access.
- `services/orchestrator` — Durable outbox publisher, dispatcher, supervisor, fenced leases,
  budget accounting, verification dispatch, state machine, report finalizer.
- `services/agent` — Explorer + Functional agents, Playwright browser layer, SSRF/network policy,
  policy gate, redaction, independent verifier worker, FIFO worker.
- `apps/demo-booking` — Seeded benchmark app with 15 planted defects and `clean` / `defective`
  modes, deterministic reset, and isolation tests.
- `benchmarks` — Harness, metrics, adjudication, qualification logic.
- `packages/contracts` — Versioned JSON Schema + generated Python/TypeScript contracts.
- `packages/runtime` — Shared messaging, leases, outbox, structured logging.

## Proof-carrying outputs

From a verified finding, Sentinel produces:

1. **Evidence bundle** — masked screenshot, replayable action trace, action log; every artifact
   has a SHA-256 hash, size, policy version, and redaction status.
2. **Verification record** — both replay attempts and their outcomes, assertion details, evidence
   completeness, and release eligibility.
3. **Exports** — immutable report snapshot as JSON, Markdown, and SARIF 2.1.0.
4. **Regression test** — `GET /findings/{id}/regression` returns a standalone Playwright
   TypeScript test that asserts the expected behavior; it fails on the defective build and passes
   once the defect is fixed.
5. **CI gate** — `python scripts/gate_report.py report.json` exits non-zero when a report
   contains release-eligible defects, so Sentinel can block a release pipeline.

Example generated regression test (abridged):

```ts
// Generated by Fynryx Sentinel from a verified finding.
// Finding: <id> — Verification: CONFIRMED (COMPLETE evidence)
import { test, expect } from "@playwright/test";

test("Checkout total does not recompute when seat count changes", async ({ page }) => {
  await page.goto("http://localhost:3011/checkout?date=2025-12-20");
  await page.getByRole("combobox", { name: "Seats", exact: true }).selectOption("2");
  await expect(page.locator("#total")).toContainText("240.00");
});
```

## Live proof with Fireworks Nexus

The inference layer is provider-agnostic and speaks the OpenAI-compatible API. In development we
run Sentinel against **Fireworks Nexus** using `deepseek/deepseek-v4.1-flash-eco` (configured via
`INFERENCE_BASE_URL`, `INFERENCE_API_KEY`, `MODEL_EXPLORE`, `MODEL_FUNCTIONAL`, `MODEL_VERIFY`).

In a real local run against the defective demo-booking app, Sentinel:

- navigated search → results → checkout and changed the seat count;
- observed that the total stayed at `120.00` instead of recomputing;
- emitted a candidate with an observable assertion (`TEXT_CONTAINS #total = 240.00`);
- independently replayed the trace twice in fresh contexts → `CONFIRMED`, `COMPLETE` evidence,
  `release_eligible=true`;
- stored screenshot, trace, and action-log artifacts and produced a final report.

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
python -m pytest -q            # unit, integration, security, reliability tests
cd apps/web && npx --no-install tsc --noEmit
cd apps/web && npx --no-install playwright test   # live web e2e (needs local services)
```

Seed the private MVP (default project, demo user, authorized demo target):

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
scripts              Seed, preflight, OpenAPI export, release gate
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

MVP implemented end-to-end. Verified locally with unit/integration/security/reliability suites,
a deterministic vertical slice, live web e2e tests, and a real Nexus-backed live discovery run.
See `docs/qualification/` for gate evidence and remaining operational prerequisites (full Docker
boundary tests require a host with sufficient disk).
