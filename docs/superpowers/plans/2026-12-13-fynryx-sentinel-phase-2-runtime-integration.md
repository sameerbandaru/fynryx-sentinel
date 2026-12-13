# Phase 2 — Core Runtime Integration and Release Qualification

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the existing Sentinel foundation operational end-to-end: a real Playwright browser engine driven by real inference agents, durable orchestration, independent verification, a fully defective demo target, live frontend integration, and measured release qualification.

**Scope:** Completes the approved MVP. No new product features.

**Baseline:** `feat/a-contracts` at commit `a155705` (34 commits). Checkpoint tag `phase-1-foundation`; Phase 2 integration branch `feat/phase-2-runtime`.

## 0. Approved execution amendments (normative)

1. **Traceability:** every one of the 40 audit findings maps to a task, workstream, files, regression test, gate, and remediation evidence (§1.6). No finding may be omitted.
2. **Vertical slice first:** after contracts and preflight, build one complete deterministic path (API → dispatch → agent → real Playwright → candidate → 2 verification replays → artifact storage → report → frontend) using real DB/Redis/browser/artifact storage and a recorded provider. It is not live discovery. Expand only after it works.
3. **Durable orchestration:** dispatch records and outbox entries are transactional; at-least-once delivery; idempotent consumers; fenced ownership; bounded recovery; durable acknowledgements. Test crash windows between commit/publish/claim/inference/upload/terminal transition. No run may be stranded.
4. **Browser security:** network-level isolation independent of Playwright interception; DNS rebinding, IPv4/IPv6, redirects, service workers, WebSockets; authenticated private CDP. Test isolation when interception fails. No fallback to FakeBrowserEngine in production.
5. **Verification isolation:** independent contexts and server-side isolated state per attempt; no shared-reset corruption; reset credentials/manifests unreachable by discovery agents; deterministic nine-outcome matrix.
6. **Gate order:** integrated security/reliability (including mandatory Docker boundary tests, no skips) passes before live inference. Thresholds must pass, not merely be evaluated. Failed qualification is recorded and preserved; requalification is a separately identified batch.
7. **Infrastructure:** non-destructive preflight reports disk, Docker storage, RAM, CPU, ports, dependencies. 15 GB minimum, 30–50 GB preferred. No deletion of user files, databases, volumes, project images, or containers without explicit authorization; report cleanup candidates first. If disk prevents execution/testing, mark the task **BLOCKED**, not complete.
8. **Live inference spend:** keep $2/run and $20/day. Compute the smoke reservation from the provider's actual pricing and maximum token exposure. $0.01 is provisional; report the required amount instead of bypassing enforcement. Never commit credentials or sensitive evidence.
9. **Git/review:** continue on `feat/phase-2-runtime`; preserve `phase-1-foundation` and all Phase 1 commits; milestone branches; no merge/rewrite/force-push without approval. Do not fabricate subagent availability; if unavailable, execute inline with separated workstream ownership and obtain independent review via a separate session or human.
10. **Evidence-driven completion:** each milestone reports implementation summary, changed files, commit hashes, actual commands/results, production evidence, findings resolved, review status, and blockers. Sanitize evidence. Unit tests alone never complete a task.

---

## 1. Repository audit findings

### 1.1 Critical — core capability absent

| ID | Finding | Files | Root cause | Dependencies | Remediation |
|---|---|---|---|---|---|
| C1 | No production `PlaywrightEngine`; only the interface and `FakeBrowserEngine` exist | `services/agent/browser/interface.py`, `fake_engine.py` | Task E1 delivered locators/traces but not the engine | policy gate, SSRF, observation | Implement `engine.py` + `playwright_context.py` |
| C2 | Agent worker is a no-op (`sleep(5)`) | `services/agent/worker.py` | Placeholder committed in I2 | dispatcher, AgentContext | Replace with durable job consumer |
| C3 | Orchestrator only publishes outbox events and prints them; no claim or dispatch | `services/orchestrator/worker.py` | Placeholder committed in I2 | outbox, leases, state machine | Implement dispatcher/supervisor |
| C4 | `run_agent` calls `ctx` methods that have no production implementation | `services/agent/runtime/loop.py` | Only a fake context exists in tests | provider, engine, budget, leases | Implement `AgentContext` and tool executor |
| C5 | No verification worker; `replay()` is only called by tests | `services/agent/verifier/replay.py` | Verification never wired to lifecycle | dispatcher, engine, DB | Add verifier job + worker |
| C6 | No persistence of `verification_attempts`, `agent_executions`, `run_transitions`, or artifacts | `services/api/db/models.py` tables unused by runtime | No runtime writers | AgentContext, verifier | Write through every phase |
| C7 | Frontend falls back to `FIXTURE_RUNS`; no live polling, CSRF, or progress | `apps/web/lib/api/client.ts`, all pages | Fixture-backed screens from H1–H3 | API endpoints | Live client + polling + CSRF |
| C8 | Demo app is identical in clean and defective modes; defects are never applied | `apps/demo-booking/app/**`, `lib/defects.ts` | Fixture exists but unused | seed/reset | Implement 15 defects + clean mode |
| C9 | Caddy `forward_auth` targets `/auth/verify`, which does not exist | `infrastructure/Caddyfile`, `services/api` | Deployment config written before endpoint | auth | Add verify endpoint |
| C10 | Signed artifact URL points to `/artifacts/{id}/content`, which does not exist; no MinIO upload | `services/api/artifacts/signing.py`, `routes/artifacts.py` | Signing implemented in isolation | MinIO client | Add storage + content route |

### 1.2 High — controls exist but are not enforced by the integrated runtime

| ID | Finding | Files | Root cause | Remediation |
|---|---|---|---|---|
| H1 | Budget, leases, fencing, cancellation, and recovery are only exercised by unit tests | `services/orchestrator/*`, `services/agent/runtime/*` | No runtime callers | Wire into dispatcher and AgentContext |
| H2 | SSRF validator, policy gate, and redaction are not invoked in any production path | `services/agent/security/*` | No engine | Enforce per action and per request |
| H3 | Report finalization is never invoked | `services/orchestrator/reports.py` | No terminal-state consumer | Add finalizer job |
| H4 | No run progress/event API; frontend cannot show agents, journeys, or candidates | `services/api/routes/runs.py` | Only static run/findings reads | Add events/progress endpoints |
| H5 | No target/seed provisioning path; tests insert rows directly | `services/api/services/runs.py` | Admin flow omitted | Seed script + CLI |
| H6 | Live benchmark and adjudication have never executed | `benchmarks/*` | No operational runtime | Run after integration |
| H7 | Tests pass without production behavior: fake engine, fake page, fixture batches, fixture frontend | `services/agent/tests/*`, `benchmarks/tests/*`, `apps/web/tests/*` | Test doubles are the only implementation | Add real-engine and live E2E tests |
| H8 | Full Compose stack has never booted; browser image was removed | `docker-compose.yml` | Disk exhaustion | Rebuild and boot after cleanup |
| H9 | No API rate limiting or daily-spend enforcement at run creation | `services/api/routes/runs.py` | Budget module only used in tests | Enforce in service layer |
| H10 | Workers never poll `cancel_requested` | `services/agent/worker.py` | No worker | Poll at checkpoints |
| H11 | No heartbeat/lease renewal during agent execution | `services/agent/runtime/*` | No runtime | Heartbeat loop |
| H12 | Fingerprint dedupe inserts but never merges evidence | `services/agent/runtime/findings.py` | Minimal implementation | Merge evidence and attempts |
| H13 | No structured logging or correlation ids across services | all services | Not implemented | JSON logs with run/attempt/agent ids |
| H14 | Dockerfiles unpinned; demo/web install without frozen lockfile; browser entrypoint references missing `server.js` | `infrastructure/docker/*` | Skeleton images | Pin versions; add browser server |
| H15 | Backup/restore scripts listed in I1 were not created | `infrastructure/backup/` | Missing | Add and test scripts |
| H16 | Typed client is hand-written, not generated from OpenAPI | `apps/web/lib/api/client.ts` | No OpenAPI export | Generate client from FastAPI schema |

### 1.3 Medium — consistency and operational debt

| ID | Finding | Files | Remediation |
|---|---|---|---|
| M1 | API imports orchestrator `outbox` directly | `services/api/services/runs.py` | Move shared messaging into `packages/contracts`/shared module |
| M2 | Agent imports orchestrator `leases` directly | `services/agent/runtime/journeys.py` | Move lease/fencing helpers to a shared package |
| M3 | No `/auth/verify`; no administrative session revocation | `services/api/routes/auth.py` | Add both |
| M4 | No report export endpoint (JSON/Markdown) | `services/api` | Add export route |
| M5 | Demo reset route never tested for agent inaccessibility | `apps/demo-booking/app/__test__/reset/route.ts` | Add network/context isolation tests |
| M6 | Defect manifest isolation from agents is asserted only by convention | `apps/demo-booking/lib/defects.json` | Verify not served/bundled to browser |
| M7 | `run_transitions` audit rows are never written | `services/orchestrator` | Write on every transition |
| M8 | Orchestrator/agent lack health checks in Compose | `docker-compose.yml` | Add health/readiness |
| M9 | Benchmark-result immutability under retention is only lightly tested | `tests/ops` | Add frozen-result test |
| M10 | No rate-limit or daily-limit tests at the API boundary | `services/api/tests` | Add |
| M11 | No OpenAPI schema/client generation | `services/api` | Add export + generation |
| M12 | No E2E test through the real engine | `tests/` | Add deterministic engine E2E |
| M13 | No live provider smoke test | `services/agent` | Add gated live smoke |
| M14 | No execution evidence for acceptance thresholds | `benchmarks/` | Produce qualification evidence |

### 1.4 Tests that pass without exercising production behavior

| Test area | Why it passes today | Required replacement/addition |
|---|---|---|
| Agent loop | `FakeCtx` + `ScriptedProvider` | Real `AgentContext` against `PlaywrightEngine` + fake provider; live smoke separately |
| Browser interface | `FakeBrowserEngine` only | Engine contract tests against Chromium |
| Verification | `FakePage` | Real replay against demo app |
| Benchmark metrics/qualification | Fixture batches | Live batch with recorded runs |
| Frontend | Fixture runs/findings | Live backend E2E |
| Security boundary | Image-dependent tests now skip | Mandatory Docker boundary tests, no skip |

### 1.5 Production-path reachability matrix

| Component | Reachable from API request path | Reachable from a running worker | Production status |
|---|---|---|---|
| PlaywrightEngine | no | no | **missing** |
| FakeBrowserEngine | no | tests only | test-only |
| Inference adapter | no | no | unreachable |
| Policy gate | no | tests only | unreachable |
| SSRF validator | no | tests only | unreachable |
| Redaction | no | tests only | unreachable |
| Outbox enqueue | yes (run creation) | — | reachable |
| Outbox publish | — | yes (prints only) | not dispatched |
| Leases/fencing | no | tests only | unreachable |
| Budget reservations | no | tests only | unreachable |
| Verification replay | no | tests only | unreachable |
| Report finalization | no | tests only | unreachable |
| Artifact signing | yes (URL only) | no upload | partial |
| Frontend API | fixture fallback | — | mocked |

### 1.6 Traceability matrix — all 40 findings

| ID | Task | WS | Files | Regression test | Gate | Evidence |
|---|---|---|---|---|---|---|
| C1 | P2-1.1, P2-1.5 | E | `browser/engine.py`, `playwright_context.py` | `test_playwright_engine.py`, `test_browser_boundary.py` | G3, G4 | Engine E2E log + container boundary output |
| C2 | P2-2.6 | D | `agent/worker.py` | `test_worker_consumes_jobs.py` | G3 | Worker consumes dispatched job |
| C3 | P2-3.1 | C | `orchestrator/dispatcher.py` | `test_dispatcher.py` | G3 | Run claimed and transitioned |
| C4 | P2-2.1 | D | `runtime/context.py` | `test_agent_context.py` | G3 | Real context drives run |
| C5 | P2-3.3 | F | `verifier/worker.py` | `test_verifier_worker.py` | G3 | Two attempts persisted |
| C6 | P2-2.4, P2-3.3 | D/F | `runtime/artifacts.py`, DB writers | `test_persistence.py` | G3 | Row counts per phase |
| C7 | P2-5.1–5.4 | H | `apps/web/**` | live E2E specs | G5 | Browser run against live API |
| C8 | P2-4.1 | G | `demo-booking/**` | 15 defect + clean tests | G3, G7 | Defect test output |
| C9 | P2-0.6 | B | `routes/auth.py` | `test_auth_verify.py` | G2, G4 | `/auth/verify` 200/401 |
| C10 | P2-3.5 | B/C | `artifacts/storage.py`, content route | `test_artifact_content.py` | G3 | Signed fetch + 410 |
| H1 | P2-2.1, P2-3.2 | C/D | context, supervisor | `test_budget_enforcement.py`, `test_cancellation.py` | G3, G4 | Budget/lease/cancel logs |
| H2 | P2-1.2, P2-1.4 | E | engine, tools | `test_engine_network_policy.py`, `test_tool_policy.py` | G3, G4 | Denied action evidence |
| H3 | P2-3.4 | C | `orchestrator/finalizer.py` | `test_finalizer.py` | G3 | Immutable report row |
| H4 | P2-5.2 | H | progress route/page | `test_progress.spec.ts` | G5 | Live progress screenshot |
| H5 | P2-0.7 | B | `scripts/seed.py` | `test_seed.py` | G2 | Seeded target/project |
| H6 | P2-6.2 | I | `benchmarks/*` | qualification evidence | G7 | Batch report |
| H7 | P2-VS.1, P2-6.3 | all | E2E suites | `test_vertical_slice.py` | G3, G4 | Real-path test output |
| H8 | P2-0.3, P2-6.3 | I | preflight, compose | `test_compose_boot.py` | G2 | Preflight + boot output |
| H9 | P2-0.8 | B | rate-limit middleware | `test_rate_limit.py` | G4 | 429 evidence |
| H10 | P2-2.1, P2-3.2 | C/D | cancellation poll | `test_cancellation.py` | G3 | Cancelled run evidence |
| H11 | P2-2.1 | D | heartbeat | `test_heartbeat.py` | G3 | Lease renewal rows |
| H12 | P2-2.4 | D | findings merge | `test_finding_merge.py` | G3 | Merged evidence rows |
| H13 | P2-0.9 | I | logging middleware | `test_logging.py` | G4 | Correlation id in logs |
| H14 | P2-0.10 | I | Dockerfiles, compose, CI | `test_pinned_images.py` | G2 | Digest/pin output |
| H15 | P2-0.11 | I | `infrastructure/backup/*` | `test_backup_restore.py` | G11 | Restore evidence |
| H16 | P2-5.1 | H | generated client | `tsc`, live E2E | G5 | Generated client diff |
| M1 | P2-0.5 | A/C | shared messaging package | `test_shared_outbox.py` | G1 | Import path evidence |
| M2 | P2-0.5 | A/C | shared fencing package | `test_shared_leases.py` | G1 | Import path evidence |
| M3 | P2-0.6 | B | auth verify + revoke | `test_session_revoke.py` | G4 | Revoked session 401 |
| M4 | P2-3.4 | B/C | report export routes | `test_report_export.py` | G5 | JSON/Markdown export |
| M5 | P2-4.2 | G | reset isolation | `test_benchmark_isolation.py` | G4 | Agent denied reset |
| M6 | P2-4.2 | G | manifest isolation | `test_benchmark_isolation.py` | G4 | Manifest unreachable |
| M7 | P2-3.2 | C | transitions | `test_transitions.py` | G3 | Transition audit rows |
| M8 | P2-0.12 | I | worker health | `test_worker_health.py` | G2 | `/health` 200 |
| M9 | P2-0.13 | G/I | retention test | `test_benchmark_immutability.py` | G7 | Frozen result survives expiry |
| M10 | P2-0.8 | B | admission tests | `test_admission.py` | G4 | Limit rejection evidence |
| M11 | P2-5.1 | B/H | OpenAPI export | `test_openapi.py` | G5 | Schema artifact |
| M12 | P2-VS.1 | all | E2E | `test_vertical_slice.py` | G3 | Real-path evidence |
| M13 | P2-6.1 | I | live smoke | `tests/live/test_provider_smoke.py` | G6 | Usage + cost record |
| M14 | P2-6.2 | I | qualification report | `docs/qualification/*` | G7–G9 | Metrics report |

---

## 2. Infrastructure prerequisites

### 2.1 Required capacity

| Resource | Minimum | Recommended | Notes |
|---|---|---|---|---|
| Free disk | 15 GB | **30–50 GB** | Browser image ~3.3 GB, build cache ~3 GB, node_modules/pnpm ~2 GB, DB/Redis/MinIO ~1 GB, artifacts/benchmarks 2–5 GB, plus working headroom |
| RAM | 8 GB | 16 GB | Browser + Next.js + Postgres + MinIO |
| CPU | 4 cores | 8 cores | Two concurrent agents + browser |
| Network | Provider API + demo app egress | — | Egress proxy allowlist |
| Ports | 80/443, 5432, 6379/6379, 9000/9001 | — | Compose internal |

Current host: **~271 MB free** — insufficient. Preflight must report host disk, Docker storage
capacity, RAM, CPU, required ports, and dependency readiness. Planning, source inspection, and
lightweight tasks may proceed; any task that cannot be executed or tested is marked **BLOCKED**,
never complete.

### 2.2 Safe cleanup (requires user authorization for anything beyond caches)

Safe without approval (reproducible caches only):
- `docker builder prune -f`
- `docker image prune -f` (dangling only)
- `pnpm store prune`
- `uv cache clean --force`
- Remove stale test containers (`sentinel-test-pg`)

Requires explicit authorization:
- `docker volume prune`, deleting named volumes, deleting databases, deleting repository files, deleting user images (`sd-di-api`, `pgsty/*`, `node:20-bookworm`, etc.).

### 2.3 Rebuild sequence once space is available

1. `docker build -t sentinel-browser:test -f infrastructure/docker/browser.Dockerfile .`
2. `npx pnpm -C apps/web exec playwright install chromium`
3. `docker compose build`
4. `docker compose up -d` and verify `/ready` returns 200.
5. Run mandatory Docker boundary tests; a skip is a failure.

---

## 3. Git strategy

- Preserve all 34 commits. No history rewrite, force-push, branch deletion, or merge to `main` without approval.
- Checkpoint: annotated tag `phase-1-foundation` at `a155705`.
- Integration branch for this phase: `feat/phase-2-runtime` (created from the checkpoint).
- `feat/a-contracts` remains the historical Phase 1 branch. It contains all nine workstreams; do not add more work to it.
- One feature branch per milestone: `feat/p2-browser`, `feat/p2-agent`, `feat/p2-orchestration`, `feat/p2-demo`, `feat/p2-web`, `feat/p2-qualification`.
- PR per milestone; CI green; independent review (separate session/human if subagents unavailable); squash-merge into `feat/phase-2-runtime`.
- Tags after gates: `p2-g0` … `p2-g11`.

---

## 3.1 Key production interfaces (frozen for this phase)

These signatures are the contract between milestones. Implementers must not invent parallel
interfaces.

```python
# services/agent/browser/engine.py
class PlaywrightEngine:
    def __init__(self, cdp_url: str, limits: BrowserLimits): ...
    def open_context(self, policy: RunPolicySnapshot) -> "PlaywrightContext": ...

class PlaywrightContext:
    def observe(self) -> PageState: ...
    def act(self, action: AgentAction) -> ActionResult: ...
    def reset_state(self, seed: int) -> None: ...
    def close(self) -> None: ...
    def screenshot(self, mask: list[str]) -> bytes: ...
```

```python
# services/agent/runtime/context.py
class AgentContext:
    run_id: str
    role: AgentRole
    lease: Lease
    policy: RunPolicySnapshot
    limits: ExecutionLimits

    def observe(self) -> PageState: ...
    def prompt(self, obs: PageState, tools: list[dict]) -> list[dict]: ...
    def execute(self, action: AgentAction) -> ActionResult: ...
    def cancelled(self) -> bool: ...
    def reserve_inference(self, request: InferenceRequest) -> Reservation: ...
    def settle_inference(self, reservation: Reservation, usage: InferenceUsage) -> None: ...
    def heartbeat(self) -> None: ...
```

```python
# services/orchestrator/dispatcher.py
def dispatch_once(db, queue) -> int:
    """Claim one run with a lease, transition QUEUED -> RUNNING, enqueue agent jobs.
    Duplicate delivery is a no-op; stale attempts raise StaleWorkerError."""

# services/orchestrator/verify_dispatch.py
def enqueue_verification(db, queue, run_id: str) -> int:
    """Enqueue each candidate exactly once for two replay attempts."""

# services/agent/verifier/worker.py
def verify_finding(ctx: VerifierContext, finding_id: str) -> VerificationStatus:
    """Two deterministic replays; persist both attempts; no LLM judgment."""
```

```json
// contracts-v2: AgentEvent
{
  "type": "object",
  "required": ["run_id", "seq", "kind", "payload", "at"],
  "properties": {
    "run_id": {"type": "string"},
    "seq": {"type": "integer", "minimum": 0},
    "kind": {"enum": ["RUN_STATE", "AGENT_ACTION", "JOURNEY", "CANDIDATE", "VERIFICATION", "ARTIFACT", "TERMINATION"]},
    "payload": {"type": "object"},
    "at": {"type": "string"}
  }
}
```

## 3.2 Defect matrix (must be genuinely present in defective mode)

| ID | Category | Route | Behaviour in defective mode | Clean-mode expectation | Independent test |
|---|---|---|---|---|---|
| F-01 | functional | `/checkout` | total not recomputed after seat change | total = fare × seats | change seats; assert total |
| F-02 | functional | `/results` | end date excluded from filter | end date inclusive | filter range; assert last day |
| F-03 | functional | `/checkout` | promo code does not reduce total | promo reduces total | apply promo; assert total |
| F-04 | functional | `/confirmation` | guest name not echoed | confirmation echoes name | submit name; assert text |
| F-05 | functional | `/search` | filters lost on return | filters persist | navigate away/back; assert state |
| F-06 | functional | `/results` | price sort is lexicographic | numeric sort | sort; assert order |
| N-01 | console/network | `/results` | image request 404 | asset 200 | intercept responses |
| N-02 | console/network | `/checkout` | availability 500 | availability 200 | intercept responses |
| N-03 | console/network | `/confirmation` | uncaught exception logged | no exception | capture console |
| N-04 | console/network | `/account` | profile 401 after refresh | refresh succeeds | reload; assert session |
| V-01 | validation/UX | `/checkout` | empty name submits | inline validation | submit empty; assert error |
| V-02 | validation/UX | `/checkout` | invalid date range submits | validation error | submit invalid range |
| V-03 | validation/UX | `/results` | empty state is blank | explanatory empty state | force empty; assert copy |
| V-04 | validation/UX | `/checkout` | submit enabled while pending | disabled while pending | delay response; assert disabled |
| V-05 | validation/UX | `/account` | raw exception text shown | human-readable message | force error; assert copy |

Each row requires one test in `defective` mode and one in `clean` mode. Defect manifests, hints,
reset controls, and scoring must not be reachable from agent contexts.

## 4. Milestones and file-level tasks

### Milestone P2-0 — Baseline, contracts, prerequisites

#### Task P2-0.1: Audit record and checkpoint
**Owner:** WS-A
**Files:** `docs/audits/2026-12-13-runtime-audit.md`, `docs/superpowers/plans/2026-12-13-fynryx-sentinel-phase-2-runtime-integration.md`
- [ ] Commit this audit and plan.
- [ ] Verify tag `phase-1-foundation` and branch `feat/phase-2-runtime`.
- [ ] Add `docs/audits/` index entry.
- [ ] Commit `docs: add Phase 2 audit and plan`.

#### Task P2-0.2: Contract additions (`contracts-v2`)
**Owner:** WS-A
**Files:** `packages/contracts/schemas/contracts.json`, `packages/contracts/python/fynryx_contracts/enums.py`, `docs/decisions/0001-contracts-v2.md`
**Interfaces:** `AgentEvent`, `RunJob`, `ArtifactUpload`, `RunProgress`, `VerificationJob`.
- [ ] Write failing schema tests for the new contracts.
- [ ] Add schemas; regenerate Python/TS; bump to `contracts-v2`.
- [ ] Add ADR; update drift check.
- [ ] Commit and tag `contracts-v2`.

#### Task P2-0.3: Infrastructure preflight
**Owner:** WS-I
**Files:** `scripts/preflight.py`, `scripts/cleanup-caches.sh`, `docs/operations/infrastructure.md`
- [ ] Test asserts preflight fails below 15 GB and reports each required image/service.
- [ ] Implement checks (disk, Docker, Node, Python, ports, image presence).
- [ ] Document cleanup and non-destructive rules.
- [ ] Report disk, Docker storage, RAM, CPU, ports, and dependency readiness.
- [ ] Mark heavy tasks **BLOCKED** when disk is below 15 GB.
- [ ] Commit `feat(ops): add infrastructure preflight`.

#### Task P2-0.4: Traceability matrix
**Owner:** WS-A
**Files:** `docs/audits/2026-12-13-traceability.md`
- [ ] Encode §1.6 as a checked-in matrix.
- [ ] Test: every audit ID appears exactly once and maps to an existing task.
- [ ] Commit.

#### Task P2-0.5: Shared messaging and fencing utilities
**Owner:** WS-A/WS-C
**Files:** `packages/runtime/outbox.py`, `packages/runtime/leases.py`, `packages/runtime/consumer.py`, tests.
- [ ] Failing test: API and orchestrator import the shared outbox; agent and orchestrator import the shared lease/fencing helpers.
- [ ] Move modules; update imports; no duplicate implementations.
- [ ] Commit.

#### Task P2-0.6: Auth verification and session revocation
**Owner:** WS-B
**Files:** `services/api/routes/auth.py`, tests.
- [ ] Failing test: `/auth/verify` returns 200 for a valid session and 401 otherwise.
- [ ] Failing test: administrative revocation invalidates the session on the next request.
- [ ] Implement both; wire Caddy `forward_auth`.
- [ ] Commit.

#### Task P2-0.7: Authorized target and seed provisioning
**Owner:** WS-B
**Files:** `scripts/seed.py`, `services/api/services/targets.py`, tests.
- [ ] Failing test: seeding creates a project, user, authorized target, and demo credentials idempotently.
- [ ] Implement CLI; document usage.
- [ ] Commit.

#### Task P2-0.8: API rate limiting and admission control
**Owner:** WS-B
**Files:** `services/api/middleware/limits.py`, `services/api/services/runs.py`, tests.
- [ ] Failing test: requests over the configured rate return 429.
- [ ] Failing test: run creation is rejected when the daily budget is exhausted or concurrency exceeds the limit.
- [ ] Implement; record rejection reason.
- [ ] Commit.

#### Task P2-0.9: Structured logging and correlation IDs
**Owner:** WS-I
**Files:** `services/api/middleware/logging.py`, `services/orchestrator/logging.py`, `services/agent/logging.py`, tests.
- [ ] Failing test: every log line is JSON and carries `run_id`/`attempt_id`/`agent_id` when in scope.
- [ ] Failing test: log scrubber removes provider keys and session cookies.
- [ ] Implement middleware/context propagation.
- [ ] Commit.

#### Task P2-0.10: Pinned images and frozen lockfiles
**Owner:** WS-I
**Files:** `infrastructure/docker/*.Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`
- [ ] Failing test: every production image is pinned by digest or immutable tag; no `latest`.
- [ ] Failing test: Docker builds use `--frozen-lockfile`.
- [ ] Implement pins; update CI.
- [ ] Commit.

#### Task P2-0.11: Backup and restore
**Owner:** WS-I
**Files:** `infrastructure/backup/backup.sh`, `restore.sh`, `docs/operations/backup.md`, tests.
- [ ] Failing test: backup then restore into a scratch database reproduces row counts.
- [ ] Implement scripts with non-destructive targets.
- [ ] Commit.

#### Task P2-0.12: Worker health and readiness
**Owner:** WS-I
**Files:** `services/orchestrator/health.py`, `services/agent/health.py`, `docker-compose.yml`, tests.
- [ ] Failing test: worker `/health` and `/ready` reflect queue/database state.
- [ ] Implement and add Compose healthchecks.
- [ ] Commit.

#### Task P2-0.13: Benchmark immutability under retention
**Owner:** WS-G/WS-I
**Files:** `tests/ops/test_benchmark_immutability.py`
- [ ] Failing test: expired artifacts and 180-day retention never mutate a stored benchmark result.
- [ ] Implement any missing guard; commit.

---

### Milestone P2-1 — Real browser execution (WS-E)

#### Task P2-1.1: `PlaywrightEngine` and context lifecycle
**Files:** `services/agent/browser/engine.py`, `services/agent/browser/playwright_context.py`, `services/agent/browser/server.js`, `services/agent/tests/test_playwright_engine.py`
**Interfaces:** implements `BrowserEngine.open_context(policy) -> BrowserContext`; `PlaywrightContext.observe/act/reset_state/close`.
- [ ] Failing test: connect to Chromium over CDP, open a context, navigate to the demo app, observe URL/title, close; assert no leaked contexts.
- [ ] Failing test: action beyond the 15-minute run budget or max actions raises `ExecutionLimit`.
- [ ] Implement launch/connect, isolated context, bounded timeouts, cleanup.
- [ ] Commit `feat(browser): add PlaywrightEngine`.

#### Task P2-1.2: Network policy enforcement inside the engine
**Files:** `services/agent/browser/playwright_context.py`, `services/agent/security/ssrf.py`, `services/agent/tests/test_engine_network_policy.py`
- [ ] Failing test: navigation to `169.254.169.254`, `127.0.0.1`, `file://`, and a non-allowlisted host is aborted; every redirect hop revalidated.
- [ ] Failing test: subresource and WebSocket requests outside the allowlist are aborted.
- [ ] Implement route interception calling `validate_url`/`validate_redirect_chain`; fail closed.
- [ ] Commit.

#### Task P2-1.3: Observations, screenshots, console/network capture
**Files:** `services/agent/browser/playwright_context.py`, `services/agent/runtime/observation.py`, tests.
- [ ] Failing test: observation includes URL, a11y snapshot, last 20 console events, failed requests, and a masked screenshot; password fields are masked.
- [ ] Failing test: provider-bound observation passes redaction (no secrets).
- [ ] Implement capture with bounded buffers and Playwright masking.
- [ ] Commit.

#### Task P2-1.4: Tool executor and trace recording
**Files:** `services/agent/runtime/tools.py`, `services/agent/runtime/trace_executor.py`, tests.
- [ ] Failing tests for every tool: `navigate`, `snapshot`, `click`, `type`, `select_option`, `press_key`, `scroll`, `wait_for`, `extract`, `assert`, `screenshot`, `finish`.
- [ ] Failing test: destructive route denied before execution; unknown Observe navigation fails closed.
- [ ] Failing test: every executed action produces a replayable `ActionStep` with locator, params, preconditions, state ref.
- [ ] Implement tool dispatch through `authorize` then engine; record traces.
- [ ] Commit.

#### Task P2-1.5: Isolation integration
**Files:** `services/agent/browser/server.js`, `infrastructure/docker/browser.Dockerfile`, `docker-compose.yml`, `tests/security/test_browser_boundary.py`
- [ ] Failing mandatory test: browser container has no provider env, runs non-root, cannot reach `api`, and accepts CDP only from the agent.
- [ ] Implement browser server (CDP endpoint), compose wiring, egress-only network.
- [ ] Remove the skip: a missing image or failed test is a release failure.
- [ ] Commit.

#### Task P2-1.6: Network isolation independent of interception
**Owner:** WS-E
**Files:** `infrastructure/docker/browser.Dockerfile`, `infrastructure/docker/browser-entrypoint.sh`, `docker-compose.yml`, `tests/security/test_network_isolation.py`
- [ ] Failing test: with Playwright interception disabled, the browser still cannot reach `api`, `postgres`, `redis`, MinIO admin, metadata, or the internet except the allowlisted demo origin.
- [ ] Failing test: service workers and WebSockets outside the allowlist are blocked.
- [ ] Failing test: CDP is authenticated and unreachable from other containers.
- [ ] Implement egress proxy/network policy and CDP token.
- [ ] Commit.

---

### Milestone P2-2 — Inference-driven agents (WS-D)

#### Task P2-2.1: Production `AgentContext`
**Files:** `services/agent/runtime/context.py`, `services/agent/runtime/budget_client.py`, `services/agent/runtime/cancellation.py`, tests.
**Interfaces:** `AgentContext` with `observe`, `prompt`, `execute`, `cancelled`, `budget`, `limits`, `policy`, `persist_*`.
- [ ] Failing test: context claims a lease, renews heartbeat, and rejects stale writes.
- [ ] Failing test: context reserves max cost before each provider call and settles actual usage.
- [ ] Failing test: context polls `cancel_requested` before every provider/tool call.
- [ ] Implement; wire lease, budget, cancellation, limits, persistence.
- [ ] Commit.

#### Task P2-2.2: Explorer agent
**Files:** `services/agent/runtime/explorer.py`, `services/agent/runtime/prompts.py`, tests.
- [ ] Failing test (fake provider): Explorer discovers `/search → /results → /checkout`, publishes at least one journey incrementally, and stops at limits.
- [ ] Implement system prompt, tool schema, journey publication.
- [ ] Commit.

#### Task P2-2.3: Functional agent
**Files:** `services/agent/runtime/functional.py`, `services/agent/runtime/prompts.py`, tests.
- [ ] Failing test (fake provider): Functional claims a journey, exercises a form, emits a candidate with a justified assertion and fingerprint.
- [ ] Failing test: equivalent candidates merge without duplicating findings.
- [ ] Implement claim loop, form interaction, candidate emission.
- [ ] Commit.

#### Task P2-2.4: Persistence and evidence
**Files:** `services/agent/runtime/context.py`, `services/agent/runtime/artifacts.py`, tests.
- [ ] Failing tests: `agent_executions`, `journeys`, `findings`, `run_transitions`, and `artifacts` rows are written for a run.
- [ ] Implement MinIO upload, artifact metadata, evidence links.
- [ ] Commit.

#### Task P2-2.5: Deterministic and live agent tests
**Files:** `services/agent/tests/test_explorer.py`, `test_functional.py`, `tests/live/test_provider_smoke.py`
- [ ] Recorded-provider tests cover both roles deterministically.
- [ ] A gated live smoke test computes its reservation from actual pricing and maximum token exposure; report the required amount if $0.01 is insufficient.
- [ ] Commit.

#### Task P2-2.6: Production agent worker entrypoint
**Owner:** WS-D
**Files:** `services/agent/worker.py`, `services/agent/tests/test_worker_consumes_jobs.py`
- [ ] Failing test: the worker consumes a real dispatched job from Redis, claims its lease, runs the assigned role, and acknowledges durably.
- [ ] Failing test: duplicate delivery does not start a second execution.
- [ ] Failing test: a crash after claim and before ack leaves the job recoverable after lease expiry.
- [ ] Implement the consumer loop; no `sleep` placeholder remains.
- [ ] Commit.

---

### Milestone P2-3 — Orchestration lifecycle (WS-C)

#### Task P2-3.1: Durable dispatcher
**Files:** `services/orchestrator/dispatcher.py`, `services/orchestrator/jobs.py`, `services/orchestrator/worker.py`, tests.
- [ ] Failing test: `run.created` event is consumed once; the run is claimed with a lease and moved to `RUNNING`.
- [ ] Failing test: duplicate delivery does not create a second execution.
- [ ] Failing test: a stale worker cannot transition the run.
- [ ] Implement Redis job delivery, claim, state transition, Explorer/Functional dispatch.
- [ ] Commit.

#### Task P2-3.2: Run supervisor
**Files:** `services/orchestrator/supervisor.py`, tests.
- [ ] Failing tests: timeout, budget exhaustion, cancellation, authorization revocation, worker crash, and max recovery attempts each end in the correct terminal state with partial results preserved.
- [ ] Implement supervisor loop with heartbeats, recovery, transition audit rows.
- [ ] Commit.

#### Task P2-3.3: Verification worker
**Files:** `services/agent/verifier/worker.py`, `services/orchestrator/verify_dispatch.py`, tests.
- [ ] Failing test: every candidate is enqueued once; verifier performs exactly two attempts; `verification_attempts` rows persist.
- [ ] Failing test: all nine outcomes map correctly against the real demo app; execution failure yields `inconclusive`.
- [ ] Implement replay against a fresh context with seed reset; update finding status, evidence completeness, release eligibility.
- [ ] Commit.

#### Task P2-3.4: Report finalization and export
**Files:** `services/orchestrator/finalizer.py`, `services/api/routes/reports.py`, tests.
- [ ] Failing test: terminal run produces one immutable report snapshot; re-delivery is idempotent; partial runs preserve the termination reason.
- [ ] Failing test: JSON and Markdown export endpoints return the snapshot.
- [ ] Implement finalizer and export routes.
- [ ] Commit.

#### Task P2-3.5: Artifact storage and signed content
**Files:** `services/api/artifacts/storage.py`, `services/api/routes/artifacts.py`, tests.
- [ ] Failing test: uploaded artifact is retrievable only with a valid unexpired signature; withheld artifacts return 410.
- [ ] Implement MinIO upload/download, content route, retention.
- [ ] Commit.

#### Task P2-3.6: Crash-window durability tests
**Owner:** WS-C
**Files:** `tests/reliability/test_crash_windows.py`, `services/orchestrator/recovery.py`
- [ ] Failing tests inject failure between: DB commit and outbox publish; publish and claim; claim and inference; inference and artifact upload; artifact upload and terminal transition.
- [ ] Failing test: after each crash, a recovery pass resumes or safely terminates the run; no run remains permanently stranded.
- [ ] Implement durable acknowledgement and recovery sweeps.
- [ ] Commit.

#### Task P2-3.7: Verification state isolation
**Owner:** WS-F
**Files:** `services/agent/verifier/worker.py`, `apps/demo-booking/app/__test__/reset/route.ts`, `tests/reliability/test_verification_isolation.py`
- [ ] Failing test: concurrent verification attempts use separate contexts and isolated server-side state; neither sees the other's mutations.
- [ ] Failing test: a discovery agent cannot obtain the reset token or reset state.
- [ ] Implement per-attempt state namespace/reset token scoping.
- [ ] Commit.

---

### Milestone P2-VS — Deterministic operational vertical slice (all workstreams)

This milestone is the first proof that the product is operational. It uses the real database, Redis,
browser engine, and artifact storage with a recorded inference provider. It is **not** live
discovery and must not be presented as such.

#### Task P2-VS.1: End-to-end deterministic slice
**Files:** `tests/e2e/test_vertical_slice.py`, minimal wiring in `services/api`, `services/orchestrator`, `services/agent`, `apps/web`.
- [ ] Failing test: create a run via the API; outbox row and dispatch job commit atomically.
- [ ] Failing test: dispatcher claims the run, the agent worker consumes the job, and the real Playwright engine navigates the demo app.
- [ ] Failing test: one candidate finding is persisted with an assertion and trace.
- [ ] Failing test: exactly two verification attempts run in isolated contexts and persist `verification_attempts`.
- [ ] Failing test: evidence is uploaded to artifact storage and linked to the finding.
- [ ] Failing test: report finalization writes one immutable snapshot.
- [ ] Failing test: the frontend displays the run, candidate, verification status, and evidence from the live API.
- [ ] Implement only the minimum needed to pass; no fallback to `FakeBrowserEngine`.
- [ ] Record evidence under `docs/qualification/gates/G3.md`.
- [ ] Commit `feat: add deterministic operational vertical slice`.

Only after this task passes may the remaining tools, defects, and frontend coverage be expanded.

---

### Milestone P2-4 — Demo application defects (WS-G)

#### Task P2-4.1: Implement all 15 defects
**Files:** `apps/demo-booking/lib/defects.ts`, `apps/demo-booking/lib/apply-defects.ts`, all `app/**/page.tsx`, `app/api/**/route.ts`, tests.
- [ ] One failing test per defect in `defective` mode, and one clean-mode test proving the defect is absent.
- [ ] Implement 6 functional, 4 console/network, 5 validation/UX defects with state dependencies.
- [ ] Implement deterministic seed and reset (`X-Verifier-Token`).
- [ ] Commit.

#### Task P2-4.2: Benchmark isolation
**Files:** `apps/demo-booking/middleware.ts`, `tests/security/test_benchmark_isolation.py`
- [ ] Failing test: agent context cannot reach reset controls, defect manifests, hints, or scoring.
- [ ] Implement network/route isolation; verify manifest is not served or bundled to the browser.
- [ ] Commit.

---

### Milestone P2-5 — Frontend live integration (WS-H)

#### Task P2-5.1: Generated API client, CSRF, and live runs
**Files:** `apps/web/lib/api/client.ts`, `apps/web/lib/api/csrf.ts`, `apps/web/app/runs/page.tsx`, `new/page.tsx`, tests.
- [ ] Failing E2E: create a run through the live API, see it in the list, and poll until terminal.
- [ ] Generate the client from OpenAPI; remove `FIXTURE_RUNS`.
- [ ] Implement CSRF token handling and session errors.
- [ ] Commit.

#### Task P2-5.2: Run progress and cancellation
**Files:** `apps/web/app/runs/[id]/page.tsx`, `apps/web/components/run-progress.tsx`, API progress route.
- [ ] Failing E2E: live agent progress, journeys, candidates, cancel, and partial results.
- [ ] Implement polling of run progress events.
- [ ] Commit.

#### Task P2-5.3: Findings, evidence, export
**Files:** `apps/web/app/runs/[id]/findings/[findingId]/page.tsx`, evidence components, API report export.
- [ ] Failing E2E: verified finding shows screenshot, trace, both attempts, and export.
- [ ] Remove all fixture-only branches.
- [ ] Commit.

#### Task P2-5.4: Integrated browser verification
**Files:** `apps/web/tests/*.spec.ts`
- [ ] All existing a11y/responsive/keyboard/finding tests run against the live backend.
- [ ] Commit.

---

### Milestone P2-6 — Release qualification (WS-I)

#### Task P2-6.1: Live inference smoke
- [ ] One real run, one agent, $0.01 budget, 5 actions; record usage and outcome.
- [ ] Commit evidence to `docs/qualification/`.

#### Task P2-6.2: Predetermined qualification batch
- [ ] Fix 3 runs per environment before execution; preserve every attempt.
- [ ] Run, adjudicate every confirmed finding, compute all metrics.
- [ ] Produce `docs/qualification/2026-12-13-batch.md` with individual/median/variability.

#### Task P2-6.3: Mandatory security and reliability gates
- [ ] Docker boundary tests run and pass (no skips).
- [ ] Full suite green; record commands and output.

#### Task P2-6.4: Demo recording
- [ ] Record a genuine 2–3 minute walkthrough per `docs/demo/recording-checklist.md`.

#### Task P2-6.5: Deployment readiness review
- [ ] Independent review of compose, secrets, retention, backup/restore, and private access.
- [ ] No merge to `main` until this gate passes.

---

## 5. Dependency ordering and parallel work

```
P2-0 (contracts, shared utilities, preflight)
  ├── P2-1 minimal engine (1.1–1.4)
  ├── P2-2 minimal agents (2.1–2.4)
  ├── P2-3 minimal dispatch/verify/finalize/storage (3.1, 3.3–3.5)
  └── P2-5 minimal frontend (5.1–5.3)
                     │
                     ▼
              P2-VS.1 vertical slice  ← first operational proof
                     │
        ┌────────────┼─────────────┬──────────────┐
        ▼            ▼             ▼              ▼
   P2-1.5/1.6   P2-2.2/2.3/2.5  P2-3.2/3.6/3.7  P2-4 defects + isolation
        └────────────┴─────────────┴──────────────┘
                     │
                     ▼
              P2-5 full live coverage
                     │
                     ▼
              P2-6 qualification (strictly sequential)
```

- P2-0 is first; P2-0.2 and P2-0.3 gate all runtime work.
- The minimal path for P2-VS.1 may be built in parallel across workstreams.
- P2-VS.1 must pass before expanding tools, agent capabilities, defects, or frontend coverage.
- P2-6 is strictly last; gates G4–G6 must pass before live qualification begins.

## 6. Ownership

| Milestone | Owner |
|---|---|
| P2-0 | WS-A + WS-I |
| P2-1 | WS-E |
| P2-2 | WS-D |
| P2-3 | WS-C |
| P2-VS | all workstreams (lead: WS-C) |
| P2-4 | WS-G |
| P2-5 | WS-H |
| P2-6 | WS-I + independent reviewer |

## 7. Test-first requirements

- Every task begins with a failing test that exercises production behavior, not a fake.
- Fake engines/providers remain only for deterministic unit tests; every fake has a paired real-engine integration test.
- No mandatory security test may be skipped in a release gate.
- Live inference tests are gated by explicit environment variables and never run in PR CI.
- Recorded-provider fixtures are never used as evidence of autonomous discovery.

## 8. Sequential release gates

| Gate | Requirement |
|---|---|
| G0 | Repository audit complete and committed |
| G1 | All critical runtime gaps resolved |
| G2 | Full Compose stack boots; `/ready` 200 |
| G3 | Deterministic vertical slice: API → dispatch → agent → real browser → candidate → 2 replays → evidence → report → frontend |
| G4 | Integrated security + reliability suites pass, including mandatory Docker boundary tests; **no skips** |
| G5 | Frontend validated against the live backend |
| G6 | Genuine live inference smoke test passes (security gates already green) |
| G7 | Predetermined batch of ≥3 live runs per environment |
| G8 | Independent adjudication complete |
| G9 | All approved benchmark acceptance thresholds **pass** |
| G10 | Genuine 2–3 minute demo recorded |
| G11 | Deployment readiness independently reviewed |

**Qualification failure handling:** if G7–G9 fail, record the failure with the batch id and root
cause, preserve the original batch unchanged, and start a separately identified requalification
batch. Never edit or discard the failed batch.

**Security-before-live:** G4 must pass before G6 is attempted. A skipped mandatory security test is
a failed gate.

### 8.1 Gate evidence format

Each gate writes one file under `docs/qualification/gates/<gate>.md` containing:

- commit SHA and branch;
- exact command(s) executed;
- timestamp and duration;
- pass/fail counts and the full command output;
- artifacts (run ids, finding ids, benchmark batch id, recording path);
- reviewer name/session for independent gates.

A gate with a skipped mandatory test is recorded as **FAILED**, not passed.

### 8.2 Milestone evidence template

Every milestone report must include:

- implementation summary;
- changed files;
- commit hashes;
- exact test commands and results;
- production execution evidence (run ids, logs, artifact links);
- audit findings resolved;
- independent review status;
- remaining blockers.

Evidence must be sanitized before commit: no provider credentials, session cookies, authorization
headers, or sensitive screenshots.

## 9. Risks and assumptions

- **Disk:** execution is blocked below 15 GB free; 25 GB recommended.
- **Provider cost:** live qualification is bounded by $2/run and $20/day defaults. The smoke
  reservation is computed from actual pricing and maximum token exposure; $0.01 is provisional and
  must be reported as insufficient rather than bypassed.
- **Determinism:** the demo app must reset to a known seed before each verification attempt.
- **Isolation:** the browser container must reach only the demo app and allowlisted origins.
- **Independence:** if subagent review is unavailable, a separate session or human reviewer is required; no fabricated review results.

## 10. Definition of done

Phase 2 is done only when G0–G11 pass in order and the evidence for each gate is committed under
`docs/qualification/`. Passing unit tests alone is not completion.
