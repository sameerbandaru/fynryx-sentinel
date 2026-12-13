# Fynryx Sentinel — MVP Design Specification

**Status:** Consolidated draft — pending final approval
**Date:** 2026-12-13
**Owner:** Fynryx
**Scope:** Functional MVP for the Logits Build-tier application, built as the credible core of the commercial product.

---

## 1. Purpose

Sentinel is an autonomous application-testing system. Given an authorized target and a testing
objective, it deploys LLM-driven browser agents that explore the application, discover genuine
defects, independently reproduce them, and produce evidence-backed reports.

The MVP exists to prove one milestone:

> An AI agent can independently discover a genuine software defect, reproduce it, and provide
> actionable evidence — without a human authoring the test case beforehand.

Everything in this specification serves that milestone. Features that do not are out of scope
(§18).

---

## 2. Acceptance criteria

These are release-blocking. They are evaluated by the benchmark harness (§14) and CI (§15).
**All thresholds, execution budgets, and infrastructure capacity figures in this specification
are provisional engineering targets** until validated by actual implementation and live
evaluation; they may be adjusted only through a recorded decision, never silently.

### 2.1 Product criteria

| # | Criterion | Threshold |
|---|---|---|
| P1 | Median confirmed defect discovery rate (defective environment) | ≥ 60% |
| P2 | False-positive proportion of confirmed findings | < 15% |
| P3 | Reproduction success rate among valid, evaluable candidates | ≥ 90% |
| P4 | Adjudicated false-positive confirmed findings against the clean environment | 0 (see §2.2) |
| P5 | Evidence completeness for confirmed findings | 100% |
| P6 | Candidate confirmation rate reported alongside P3 (never suppressed) | reported |
| P7 | Mandatory security and reliability test suites | all passing |
| P8 | Genuine recorded demo, 2–3 minutes | exists, unedited in substance |

### 2.2 Metric definitions and denominators

- **Planted true positive (PTP):** a confirmed finding matched to a catalog defect by an
  adjudicator using route + assertion + failure signature. Matching is not automated solely by
  keyword.
- **Novel valid finding (NVF):** a confirmed finding that matches no catalog defect but is
  adjudicated as a genuine defect. **A confirmed finding that matches no planted defect is not
  automatically a false positive.**
- **False positive (FP):** a finding adjudicated as not a genuine defect.
- **False negative (FN):** a catalog defect never surfaced as a finding of any status.
- **Pending adjudication (PA):** a finding awaiting independent review. Not counted as FP until
  adjudicated; reported separately.
- **Adjudicated false positive (adjudicated FP):** a confirmed finding that independent review
  determines is not a genuine defect. Only adjudicated results count as false positives; a
  confirmed finding is never presumed false.

Formulas (all rates use explicit denominators; zero denominators report `n/a`, never 0):

```
discovery_rate       = unique_confirmed_planted_defects / total_planted_defects
false_positive_prop  = adjudicated_FP / (PTP + NVF + adjudicated_FP)
reproduction_success = findings_confirmed_2of2 / evaluable_candidates
candidate_confirmation_rate = confirmed_candidates / all_candidates
evidence_completeness = successfully_reproduced_with_complete_evidence / successfully_reproduced
```

`successfully_reproduced` means verification status `confirmed` (reproduced 2/2). Evidence
completeness is calculated across **all successfully reproduced findings**, not only findings
that already satisfy evidence requirements, so missing evidence cannot shrink its own
denominator.

**Metric populations are separate and explicit.** Reproduction success, evidence completeness,
adjudication, and release eligibility are computed over distinct populations:

- **Adjudication population:** every confirmed finding, **regardless of `release_eligible`**.
  Adjudicated false positives are never excluded from the false-positive metric by the
  release-eligibility filter. `release_eligible` is a presentation/qualification attribute, not
  a filter on adjudication or false-positive accounting.
- **False-positive population:** all adjudicated confirmed findings (PTP + NVF + adjudicated FP).
- **Reproduction population:** all evaluable candidates, including `unverified` outcomes and
  excluding only `inconclusive` execution failures.
- **Evidence-completeness population:** all successfully reproduced findings.
- **Release-eligible population:** confirmed findings with complete evidence and valid
  adjudication — reported separately, never substituted for the populations above.

- **Discovery denominator is always `total_planted_defects`.** The numerator counts unique
  planted defects that reached `confirmed`. A planted defect surfaced only as `intermittent`,
  `unverified`, or `inconclusive` remains in the denominator and is counted as not discovered.
  Multiple findings matching one planted defect count once.
- `evaluable_candidates` excludes `inconclusive` verification outcomes (replay could not execute)
  and counts `unverified` outcomes in the denominator. `candidate_confirmation_rate` and the
  count of `unverified`/`inconclusive` outcomes are always reported together with
  `reproduction_success`, so verification failures cannot be hidden by exclusions.
- **Clean-environment adjudication:** a confirmed finding against the clean environment is
  **not automatically invalid**. It triggers independent adjudication:
  - if adjudicated as a genuine novel defect, it is a benchmark coverage gap — the benchmark
    requires remediation and release qualification must be rerun;
  - if adjudicated incorrect, it counts as an adjudicated false positive and P4 fails.
- **Zero-result handling:**
  - Against the **defective** environment, zero candidates is a discovery failure; discovery is
    0% for that run and the run is reported as failed, not omitted.
  - Against the **clean** environment, zero candidates is acceptable **only** when the run
    satisfies the minimum coverage and successful-execution requirements below; otherwise the
    run is unreliable and does not count toward qualification.
- **Minimum coverage and successful execution (provisional defaults, configurable):**
  - successful execution: the run reaches report finalization without a product-caused
    termination, every configured discovery agent starts, and no unhandled service error
    occurs;
  - minimum coverage: at least 60% of routes in the demo application's internal route manifest
    are visited and at least 2 journeys complete their planned steps.
- **Adjudication:** every confirmed finding in every benchmark run triggers independent review
  by a human adjudicator (or a separate, recorded adjudication pass) before classification.
  Adjudication results are stored with the benchmark result. Unresolved adjudication never
  improves any acceptance metric (§14.4).

### 2.3 Commercial metrics (baseline, targets set after data collection)

Inference cost, compute cost, execution duration, cost per run, and cost per confirmed finding
are recorded per run with the provider/model/budget configuration. Commercial targets are
established after the first benchmark baselines; no target is asserted in this spec.

---

## 3. System architecture

Five components, one Docker Compose stack. No Kubernetes, Kafka, Temporal, or additional
orchestration platforms.

| Component | Responsibility |
|---|---|
| `apps/web` | Next.js 15 + TypeScript + Tailwind + shadcn/ui. Dashboard, run creation, live run view, findings, evidence viewer, report export. API client generated from OpenAPI. |
| `services/api` | FastAPI. HTTP handlers only; business logic in a service layer. Runs, findings, artifacts, auth, rate limits, spend limits. |
| `services/orchestrator` | Outbox publisher, run claim/recovery, agent dispatch, budget coordination, state transitions, finalization. |
| `services/agent` | Agent runtime, Playwright browser layer, verification replay. Container-isolated workers. |
| `apps/demo-booking` | Seeded benchmark application with `defective` and `clean` modes. |

**Infrastructure:** PostgreSQL (authoritative state), Redis (job delivery, coordination, transient
events), MinIO (private evidence artifacts), Caddy (TLS/reverse proxy), Docker Compose.

**Boundaries** — each replaceable without touching the others:
`InferenceProvider` · `BrowserEngine` · `AgentRuntime` · `Verifier` · `ReportBuilder`.
The verifier consumes the trace contract and knows nothing about how it was produced. The
report builder consumes findings and artifact metadata only.

### 3.1 Repository layout

```
fynryx-sentinel/
├── apps/
│   ├── web/
│   └── demo-booking/
├── services/
│   ├── api/
│   ├── orchestrator/
│   └── agent/
├── packages/
│   └── contracts/
├── benchmarks/
├── infrastructure/
├── tests/
├── docs/
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## 4. Shared contracts (`packages/contracts`)

Versioned JSON Schema sources, with generated Pydantic and TypeScript types. CI fails on schema
drift or incompatible change without a version bump. Contracts cover:

- `Run`, `RunState`, `TerminationReason`, `RunPolicySnapshot`
- `AgentExecution`, `AgentAction`, `AgentEvent`, `JourneyTrace`, `Journey`
- `Finding`, `FindingCategory`, `FindingFingerprint`, `ObservableAssertion`
- `VerificationAttempt`, `VerificationOutcome`
- `Artifact`, `RedactionStatus`
- `BudgetReservation`, `InferenceUsage`, `DailySpend`
- `ExecutionLease`, `FencingToken`
- `RunReport`, `Session`, `AuthorizationTarget`

No service defines its own incompatible copy of these models.

---

## 5. Data model and reliability

PostgreSQL is authoritative. Redis is delivery/coordination/transient events only.

### 5.1 Tables

| Table | Principal columns | Constraints / indexes |
|---|---|---|
| `projects` | id, name, created_at | |
| `users` | id, email, password_hash (Argon2id), role, disabled_at, created_at | unique (email) |
| `sessions` | id, user_id FK, token_hash, csrf_secret_hash, created_at, last_seen_at, expires_at, revoked_at | idx (user_id), idx (expires_at) |
| `authorized_targets` | id, project_id FK, url_pattern, mode, approved_by, approved_at, expires_at, revoked_at, revoked_by, active | unique (project_id, url_pattern) |
| `runs` | id, project_id FK, authorized_target_id FK, target_url, objective, state, termination_reason, policy_snapshot JSONB, policy_epoch, owner_worker, attempt_id, lease_expires_at, cancel_requested, budget totals, created/started/finished | idx (state), idx (lease_expires_at), idx (authorized_target_id) |
| `run_transitions` | id, run_id FK, from_state, to_state, reason, actor, at | append-only; idx (run_id, at) |
| `run_reports` | id, run_id FK, version, status (`pending`/`generated`/`superseded`), snapshot JSONB, generated_at, error | unique (run_id, version); idx (run_id, status) |
| `outbox` | id, aggregate_id, event_type, payload JSONB, published_at, attempts, last_error | idx (published_at) WHERE published_at IS NULL |
| `agent_executions` | id, run_id FK, role, state, attempt_id, heartbeat_at, usage JSONB | idx (run_id) |
| `journeys` | id, run_id FK, discovered_by, steps JSONB, routes, status, claimed_by, claim_expires_at | idx (run_id, status); lease columns |
| `findings` | id, run_id FK, fingerprint, category, title, severity, confidence, verification_status, evidence_completeness, release_eligible (derived), expected, actual, routes, elements, failure_signature | unique (run_id, fingerprint) |
| `adjudications` | id, finding_id FK, benchmark_run_id FK, outcome (`PTP`/`NVF`/`FP`/`PA`), reviewer, notes, at | idx (finding_id); immutable after write |
| `finding_evidence` | finding_id FK, artifact_id FK, role | PK (finding_id, artifact_id, role) |
| `verification_attempts` | id, finding_id FK, attempt_no, outcome, assertion_results JSONB, started/finished | unique (finding_id, attempt_no) |
| `artifacts` | id, run_id FK, kind, content_type, storage_key, sha256, size, redaction_status, policy_version, created_at, expires_at | unique (storage_key); idx (run_id, kind); idx (expires_at) |
| `budget_reservations` | id, run_id FK, agent_id, kind, state, estimated, actual, expires_at, fencing_attempt_id | idx (run_id, state); idx (expires_at) |
| `daily_spend` | spend_date PK, spent_units, reserved_units, limit_units | atomic limit enforcement |
| `benchmark_runs` | id, run_id FK, environment, config JSONB, result JSONB | |

All foreign keys enforced. All monetary/token arithmetic uses integer micro-units. Timestamps
are UTC.

### 5.2 Run state machine

```
QUEUED → RUNNING → VERIFYING → FINALIZING → COMPLETED
   │         │          │           │
   └─────────┴──────────┴───────────┴──→ FAILED | CANCELLED | TIMED_OUT | BUDGET_EXCEEDED
```

Legal transitions are enumerated in one module; any other transition raises and is audited.
Terminal states are immutable.

**Report finalization is independent of execution termination.** A report is produced by an
idempotent report job keyed by `(run_id, report_version)` in `run_reports`, driven by a durable
outbox event emitted at the moment the run enters a terminal state. The job reads persisted
findings and artifacts and inserts a `generated` report; re-delivery returns the existing
version rather than duplicating or mutating it. Report generation never transitions the run and
never requires an illegal transition out of a terminal state. The report records the execution
termination reason verbatim and is presented as partial when that reason is `CANCELLED`,
`TIMED_OUT`, or `BUDGET_EXCEEDED`; it is never presented as a completed audit.

### 5.3 Transactional outbox

Run creation (and every state change requiring a job/event) writes the row and its outbox event
in one transaction. A publisher loop marks rows published with bounded retries and records
`last_error`. Consumers are idempotent by aggregate id + event type + transition, tolerating
duplicate delivery. A recovery sweep republishes stale unpublished rows.

### 5.4 Execution leases and fencing

- Claiming a run sets `owner_worker`, a new `attempt_id` (fencing token), and `lease_expires_at`.
- Workers heartbeat; an expired lease permits reclaim with a **new** `attempt_id`.
- **Every worker mutation** — run state, journeys, findings, verification attempts, budget
  reservations, artifact metadata — is guarded by the current `attempt_id`. Stale workers are
  rejected and cannot publish authoritative results.
- Recovery is bounded (max attempts) then terminates the run with preserved partial results.

### 5.5 Budget accounting

States: `reserved → dispatched → settled` or `released`; a dispatched reservation whose outcome
is unknown becomes `uncertain`. `uncertain` reservations continue to count against the budget
conservatively until reconciled. Expired reservations are not automatically treated as unused.

Every inference call reserves **the provider's conservative maximum cost** (max output tokens ×
output price + prompt upper bound × input price) atomically before dispatch, and reconciles
actual usage after settlement. A reservation that cannot be satisfied fails the call rather than
overspending.

**Daily spending limit:** a `daily_spend` row is updated in the *same transaction* as each
reservation (`UPDATE … WHERE spent + reserved + new ≤ limit`). Concurrent runs therefore cannot
jointly exceed the daily inference limit; the transaction that would breach it is rejected and
the affected run terminates with `BUDGET_EXCEEDED`. Uncertain reservations continue to count
against the daily limit until reconciled.

A configurable share of the run budget is reserved for verification and cannot be consumed by
exploration. Inference, browser execution, and wall-clock limits are tracked separately.

### 5.6 Cancellation

`cancel_requested` is durable in Postgres. Redis pub/sub only accelerates worker interruption.
Workers abort at checkpoints before LLM/tool calls, clean up browsers, and persist partial state.
Cancelled runs finalize partial snapshots and remain `CANCELLED`.

**Bounded interruption:** in-flight inference requests use provider timeouts and a cancellation
signal with a bounded grace period; in-flight browser operations use bounded Playwright
timeouts. After the grace period the worker force-closes the browser context and process.
Provider calls that were dispatched but whose outcome is unknown become `uncertain`
reservations and are charged conservatively until reconciled (§5.5). Cleanup is idempotent and
runs on normal completion, cancellation, timeout, and lease loss.

### 5.7 Journeys and loop protection

Explorer inserts journeys incrementally; Functional claims them with
`SELECT … FOR UPDATE SKIP LOCKED` and marks them `tested`. Journey claims are leased; expired
claims are recovered and resumed/reclaimed without duplicating findings. Functional always
starts from the target URL, so an empty Explorer queue never blocks it. Agents enforce repeated
action/state detection, bounded retries, max journey depth, max actions/pages, and no-progress
termination.

---

## 6. Authorization and run policy

- Every run references a project and an `authorized_targets` entry; the URL is validated against
  it at creation and again at navigation.
- Each run stores an **immutable `policy_snapshot`**: authorized domains, execution mode,
  budget, limits, redaction policy version, model configuration.
- Agents cannot modify policy, expand domains, or grant themselves permissions. Tools receive
  the snapshot; no tool can write it.
- **Expiration and revocation:** `authorized_targets` carry `expires_at` and `revoked_at`.
  Authorization is rechecked at every navigation and tool call against the live target status
  and the run's `policy_epoch`; an immutable policy snapshot is an audit record and never
  overrides revocation. Expired or revoked authorization immediately blocks further actions.
- **Active-run revocation:** revoking a target durably sets `cancel_requested` on every active
  run using it (emergency revocation), with the same bounded cancellation and partial-result
  preservation as user cancellation. Agents cannot observe or reverse revocation.
- Private MVP: targets are manually approved. No anonymous users may initiate unrestricted
  autonomous testing.

---

## 7. Agent runtime

### 7.1 Loop

```
observe → decide (LLM structured tool call) → policy gate → act → record → repeat
```

Observation = URL, accessibility tree (primary), recent console/network events, recent actions,
remaining budget, and optionally a screenshot. Screenshots are requested selectively when
structured observations are ambiguous.

Termination: objective reached, budget/time exhausted, no progress, repeated state, or
cancellation. Every action is appended to the journey trace and artifacts upload incrementally.

### 7.2 Roles (minimal for MVP)

- **Explorer:** maps reachable routes and flows; emits journeys incrementally.
- **Functional:** consumes journeys, exercises forms/validation/boundaries, emits candidate
  findings with observable assertions.
- **UX/validation checks** are part of Functional's candidate categories in v1; a separate agent
  is not introduced unless an acceptance criterion requires it.

Explorer and Functional run concurrently in isolated browser contexts.

### 7.3 Tool contract

Tools are the only way agents affect the world. Each is JSON-schema-validated, policy-gated, and
recorded. No tool exposes shell execution, arbitrary JavaScript evaluation, filesystem access,
environment variables, or permission modification.

| Tool | Input | Notes |
|---|---|---|
| `navigate` | `{url}` | allowlist + SSRF validation per hop |
| `snapshot` | `{scope?, include_screenshot?}` | a11y tree; optional masked screenshot |
| `click` | `{ref}` | element ref from latest snapshot |
| `type` | `{ref, text, submit?}` | secret fields flagged |
| `select_option` | `{ref, value}` | |
| `press_key` | `{key}` | |
| `scroll` | `{direction, amount}` | |
| `wait_for` | `{condition, timeout_ms}` | bounded |
| `extract` | `{ref?, selector?, attribute?}` | read-only |
| `assert` | `{assertion}` | evaluates an `ObservableAssertion`; emits candidate, never marks confirmed |
| `screenshot` | `{reason, mask_refs?}` | redaction applied before upload |
| `finish` | `{summary}` | ends agent execution |

### 7.4 Findings emitted by agents

An agent emits a **candidate** with category, expected behavior (justified), actual behavior,
observable assertion, routes, elements, and the action trace. The agent's severity and
confidence are recorded as independent fields. The runtime never assigns `confirmed` — only the
verifier does.

Fingerprint = hash of (normalized affected routes, category, element identity/endpoint,
assertion identity, failure signature). Equivalent findings from different journeys merge,
preserving all supporting evidence.

### 7.5 Replayable action traces

Every action is recorded in a replayable form. Ephemeral accessibility-snapshot references are
insufficient. Each trace step contains:

- **stable element locator** — role + accessible name, test id, or a resolved CSS selector with
  a structural fingerprint; the locator is re-resolved at replay time and must be validated
  before acting;
- **action parameters** (text, key, option value, URL);
- **required preconditions** — expected URL/route, expected element presence, and any state
  assumptions;
- **relevant application state** — starting URL, demo seed, and a reference to the captured
  pre-action state (DOM snapshot/artifact).

If a precondition or locator cannot be satisfied at replay, the attempt is an execution failure
(F), classified `inconclusive` (§11) — never a silent mismatch counted as non-reproduction.

---

## 8. Inference provider interface

```
InferenceProvider
  capabilities() -> {tool_calling, structured_output, vision, max_context}
  complete(request) -> {content, tool_calls, usage, finish_reason}
  estimate_cost(request) -> micro_units
  price_usage(usage) -> micro_units
  model_for(role) -> model_id        # role ∈ {explore, functional, verify, adjudicate?}
```

- OpenAI-compatible adapter configured by base URL + model ids; works with OpenAI, Groq,
  OpenRouter, Mistral. Logits is added later as an adapter; **no agent-runtime change required**
  if Logits supports the required capabilities.
- Do not assume identical provider behavior: capability detection gates unsupported features;
  structured-output fallback to schema-validated parsing; per-provider token accounting and
  pricing; rate-limit-aware retries with backoff and timeouts; all attempts charged to the run
  budget.
- Verification may use a different model than exploration (configurable).
- Provider keys exist only in worker environments. They are never exposed to browser code, web
  bundles, logs, or artifacts.

---

## 9. Browser layer and execution modes

- **Two distinct trust zones inside `services/agent`:**
  - The **trusted agent runtime** is the process that holds inference credentials, builds
    observations, calls the provider, and enforces policy. It is not exposed to target content.
  - The **restricted browser execution environment** runs Playwright as a separate non-root
    process/container. It inherits **no inference credentials, no provider environment
    variables, and no unrestricted network access**. It reaches the target only through the
    policy-enforced egress proxy/allowlist and the controlled route to the internal demo app.
- Browser processes run with the browser sandbox enabled, read-only root filesystem except a
  scratch volume, CPU/memory/process limits, and bounded execution time. Contexts are **session
  isolation, not a security boundary**.
- The boundary between the trusted runtime and the browser environment is an **enforceable
  process and network boundary** (separate process/container, separate environment, egress
  policy), not merely a separate Playwright context. Automated security tests verify that the
  browser process cannot read inference credentials or reach internal infrastructure (§15).
- The internal demo app is reachable only through an explicitly configured controlled route
  that does not weaken global private-network restrictions.
- Console messages, failed requests, response statuses, and DOM snapshots are captured
  continuously with bounded buffers.

### 9.1 Execution modes

Permitted interactions are deterministic tool allowlists enforced by the policy gate — never
inferred from LLM intent.

| Mode | Tool allowlist | Request/action rules |
|---|---|---|
| **Observe** (default for external targets) | `navigate`, `snapshot`, `extract`, `scroll`, `wait_for`, `assert`, `screenshot`, `finish` | Read-only navigation and reads; deterministic read-only assertions permitted; forms cannot be submitted. Any navigation that is unknown or potentially state-changing **fails closed regardless of HTTP method**. |
| **Safe Test** | Observe tools + `click`, `type`, `select_option`, `press_key`, `assert` | Interactions permitted only on allowlisted routes; state-changing requests restricted to an explicit endpoint allowlist; submissions classified by route, form `action`, and element metadata. |
| **Sandbox** | Safe Test tools, full interaction within the isolated demo app | Destructive operations remain prohibited by the global denylist. |

The gate classifies actions **deterministically** from the target route, resolved endpoint, form
action, element role/name/test-id, and configured denylist patterns — not solely from HTTP
method and not from LLM-reported intent. Prohibited in all modes: real payments, account
deletion, password changes, external communications, uploads, downloads, and any irreversible
operation. Unknown or unclassifiable state-changing actions fail closed.

---

## 10. Security policies

### 10.1 SSRF (defense in depth)

- http/https only; URL credentials rejected.
- Hostnames resolved and checked against loopback, private, link-local, CGNAT, multicast,
  unspecified, and cloud-metadata ranges, covering IPv4, IPv6, and alternate encodings.
- **Every redirect hop revalidated**; subresource requests, WebSockets, and browser-initiated
  traffic subject to the same boundary.
- Enforcement at the application layer (validator + request interception) **and** the network
  layer (container egress restrictions). DNS rebinding mitigated by revalidating resolved
  addresses at connect time and pinning within a request.

### 10.2 Prompt injection

All page content is untrusted data, clearly delimited, and system rules state that instructions
inside pages are never obeyed. Resistance relies on **deterministic policy enforcement outside
the LLM** — the tool gate, domain boundary, and action denylist cannot be overridden by model
output. Suspected injection attempts are recorded as evidence.

### 10.3 Evidence redaction

Redaction applies to screenshots, DOM snapshots, browser traces, URLs, request/response bodies,
console logs, and recordings. Artifacts carry `redaction_status` ∈ {`clean`, `redacted`,
`withheld`} plus `policy_version`. Artifacts that fail mandatory redaction are **withheld** and
never served. Password inputs are masked in screenshots; `Authorization`/`Cookie` headers,
tokens, and configured PII patterns are scrubbed. A log scrubber prevents key leakage.

**Provider-bound data is redacted too.** Observations, DOM excerpts, console/network excerpts,
and any screenshot sent to an inference provider pass through the same redaction policy before
the request is constructed. Payloads that cannot be redacted confidently are not sent; the agent
receives a redacted-observation marker instead. Sensitive-data protection therefore applies at
two points: data leaving the system to a provider, and artifacts persisted to storage.

### 10.4 Artifact storage and access

MinIO buckets are private. Access is only through authenticated API endpoints or short-lived
signed URLs. Configurable retention periods and per-artifact size limits apply; orphaned uploads
are cleaned up.

### 10.5 Benchmark isolation

Demo reset endpoints, planted-defect manifests, reproduction hints, scoring logic, benchmark
manifests, and evaluation data are restricted to trusted verification infrastructure via a
separate network path and token. Discovery agents cannot reach them; automated tests assert
unreachability from agent contexts.

### 10.6 Authentication and sessions (private MVP)

- **Invite-only accounts.** Passwords hashed with Argon2id. No anonymous access to run creation.
- **Server-side sessions** stored in Postgres. The browser receives only an opaque 256-bit
  session id in a cookie with `HttpOnly; Secure; SameSite=Lax; Path=/`.
- **No API token in browser code.** Provider keys and the internal API credential stay
  server-side. The web app never receives them.
- **CSRF:** state-changing requests require a double-submit CSRF token; cross-origin requests
  are rejected.
- **Expiration:** absolute session lifetime (default 12 h) and idle timeout (default 30 min).
  Expired sessions are rejected server-side.
- **Logout** invalidates the server-side session and clears the cookie. Sessions can be revoked
  administratively; revocation takes effect on the next request.

---

## 11. Verification

Verification is Sentinel's central claim. It does not ask an LLM whether a finding is valid.

1. Replay the recorded action trace in a **fresh browser context**.
2. Evaluate the finding's `ObservableAssertion` against observable state (DOM text/state, HTTP
   status/body, console error, element presence).
3. Repeat the replay. Each attempt yields one of `reproduced` (R), `not reproduced` (N), or
   `execution failed` (F). All nine combinations are classified:

| Attempt 1 | Attempt 2 | Status |
|---|---|---|
| R | R | `confirmed` |
| R | N | `intermittent` |
| N | R | `intermittent` |
| N | N | `unverified` |
| R | F | `inconclusive` |
| N | F | `inconclusive` |
| F | R | `inconclusive` |
| F | N | `inconclusive` |
| F | F | `inconclusive` |

**Any execution failure yields `inconclusive`**, never `intermittent` or `unverified`, because
the verifier cannot establish non-reproduction.

**Verification is deterministic by default.** Outcomes are decided solely by replaying the trace
and evaluating observable assertions. Optional model assistance may summarize evidence or
propose assertions, but it **never determines whether a finding is confirmed**; a model's
judgment cannot change the outcome matrix.

4. **State isolation:** the demo app supports deterministic reset and isolated per-verification
   test-data namespaces; a fresh context alone is insufficient. For external targets, safe
   replay is used; if required state cannot be recreated, the result is `inconclusive`.

Assertions must establish an observable defect against a **justified expected behavior**. A bare
HTTP error or console warning is not automatically a functional defect. Successful
non-reproduction (`unverified`) and execution failure (`inconclusive`) are distinct. Severity,
confidence, and verification status are separate fields.

---

## 12. Reporting and evidence quality

Every confirmed finding includes:

- affected URL(s);
- severity and confidence (separate);
- justified expected behavior;
- observed actual behavior;
- actionable reproduction steps;
- screenshot evidence;
- structured action trace;
- independent verification results (both attempts).

**Three separate concepts, never collapsed into one status:**

1. `verification_status` — the deterministic replay outcome (`confirmed`, `intermittent`,
   `unverified`, `inconclusive`).
2. `evidence_completeness` — whether every mandatory evidence item was captured and retained at
   finalization time. It is computed across **all successfully reproduced findings**, not only
   findings that already meet evidence requirements (§2.2).
3. `release_eligible` — a derived flag: `verification_status = confirmed` **and**
   `evidence_completeness = complete` **and**, for benchmark runs, adjudication has classified
   the finding as valid.

A finding is presented and counted as a fully confirmed defect only when `release_eligible` is
true. Otherwise the UI shows `confirmed — evidence incomplete` (or the relevant verification
status) and the finding is excluded from confirmed benchmark counts.

**Freeze points.** Evidence completeness is frozen at **execution finalization** and recorded
with the run. Benchmark qualification results remain provisional while adjudication is pending;
once adjudication is complete the final qualification result is frozen and becomes immutable.
Temporary artifact-loading failures, signed-URL expiry, or normal retention expiry may make
evidence unavailable in the UI, but they **never retroactively change a stored historical
benchmark result**. Re-opening a frozen qualification result requires a new, separately
identified batch — never an edit to the frozen one.

A finding is never `confirmed` solely because an LLM considers it valid. Reports export as JSON
and Markdown; the web UI presents them with verification status leading the hierarchy.

---

## 13. Frontend architecture and product design

### 13.1 Information architecture

The authenticated Sentinel application is **independently deployable** (`sentinel.fynryx.com`).
The public marketing page lives within the existing Fynryx website (`fynryx.com/sentinel`) and
links to the app; it is not a route inside `apps/web`.

```
/                     Runs list (default authenticated view)
/runs/new             Create run
/runs/[id]            Run detail: live agents, journey map, candidate/findings stream
/runs/[id]/findings/[findingId]   Finding detail + evidence viewer
/targets              Authorized targets (read-only for MVP; approval is manual)
/settings             Model/budget configuration (server-side values only)
```

### 13.2 Design system — Fynryx Sentinel identity

A deliberate, restrained identity; **no generic AI-dashboard styling** (no gradients, no wall of
cards, no decorative charts).

- **Palette:** deep ink/near-black canvas, warm off-white text, one signal accent for verified
  states and one muted amber for suspected states. Semantic red reserved for confirmed
  high-severity defects only.
- **Typography:** a strong editorial sans for headings; a monospace face for traces, evidence,
  URLs, and technical values. Generous spacing; clear typographic hierarchy.
- **Layout:** list/detail with a persistent left rail; evidence presented as a linear, readable
  document rather than a card grid.
- **Verification-first hierarchy:** suspected findings are visually distinct from independently
  verified defects at every level — list, badge, detail header, and report export.
- Components follow shadcn/ui primitives with Fynryx tokens; no one-off variants.

### 13.3 Responsive behavior

Desktop-first operational UI; functional down to 768px (runs list and finding detail usable,
evidence viewer collapses to tabs). Below 768px, read-only views are supported; run creation
remains usable. No horizontal scrolling of evidence.

### 13.4 Accessibility

WCAG 2.2 AA: contrast ≥ 4.5:1 for text, visible focus states, full keyboard navigation, semantic
landmarks and headings, live-region announcements for run state changes, status conveyed by text
and icon as well as color, `prefers-reduced-motion` respected.

### 13.5 User journeys

1. **Create and watch a run:** sign in → new run (URL + objective + mode + budget) → validation
   against authorized targets → run starts → live status shows agents, journeys, candidates →
   verification → findings.
2. **Inspect a finding:** open verified finding → expected vs actual → reproduction steps →
   screenshot → action trace → both verification attempts → export.
3. **Triage suspected findings:** filter by verification status → review `unverified` /
   `intermittent` / `inconclusive` with clear labels → no false certainty.
4. **Handle a failed run:** terminated run shows termination reason, preserved partial findings,
   and what was completed.

### 13.6 UI states

Every view defines: loading (skeletons, no layout shift), empty, error, `QUEUED`, `RUNNING`,
`VERIFYING`, `FINALIZING`, `COMPLETED`, `CANCELLED`, `TIMED_OUT`, `BUDGET_EXCEEDED`, `FAILED`,
and partial-completion. Cancelled/timed-out/budget-exhausted views explicitly show preserved
results and the termination reason — never presented as a completed audit.

Evidence-specific states: **expired evidence** (signed URL expired — offer refresh, do not show
a broken image), **withheld evidence** (redaction failed — show an explicit withheld notice and
exclude the finding from fully confirmed presentation per §12), and **artifact-loading failure**
(explicit error with retry, never a silent blank). All three are announced to assistive
technology and never render as generic empty states.

---

## 14. Demo application and benchmark methodology

### 14.1 Demo app (`apps/demo-booking`)

Booking flow: search → results → seat/date selection → guest details → payment stub →
confirmation, plus account and validation pages. Deterministic seed data. Two boot modes:

- `defective` — planted defect catalog applied.
- `clean` — same app, defects removed; the false-positive control.

`POST /__test__/reset` (verifier-only network path + token) restores seed state. Defect
manifests, hints, and scoring logic are inaccessible to agents (§10.5).

### 14.2 Defect catalog (~15, internal)

| Category | Count | Requirements |
|---|---|---|
| Functional | 6 | include multi-step and state-dependent defects |
| Console & network | 4 | not concentrated on trivially detectable console errors |
| Validation & UX | 5 | include misleading states and missing validation |

Varying difficulty. Each catalog entry defines id, route, category, difficulty, reproduction
hint, and expected behavior. The catalog is a fixture unavailable to the agent runtime.

### 14.3 Benchmark harness (`benchmarks/`)

Runs Sentinel end-to-end against both environments and scores results against the manifest using
the definitions in §2.2. For **every live benchmark run** the harness records: application
version/commit, demo-app mode and seed, prompt version, provider, model per role, full
configuration, budget, inference usage/cost, compute cost, execution duration, and execution
metrics. Individual, median, and variability statistics are recorded across runs.
Recorded-provider fixtures are **never** presented as evidence of genuine autonomous discovery.

### 14.4 Deterministic CI vs. live benchmarks

- **Every PR:** unit, integration, security, and recorded-provider tests. No live inference.
- **Live inference benchmarks:** run separately from PR CI.
- **Release qualification:** ≥ 3 independent live runs per environment with identical recorded
  configuration and budgets; report individual results, medians, and variability.

**Qualification rules:**

- **Predetermined batch, no selection bias.** The qualification batch (runs, environments,
  configuration, order) is fixed in advance and recorded. **Every attempted run is preserved**,
  including failed, incomplete, and unreliable runs, and appears in the qualification results.
- **Replacement runs are exceptional.** A run may be replaced only when a **documented external
  infrastructure failure** is recorded (e.g., provider outage, host failure). Product execution
  failures — crashes, budget exhaustion, timeouts, coverage failures — are **never** replaced and
  remain visible in the qualification outcome.
- **Unresolved adjudication blocks qualification.** Any finding pending adjudication prevents
  acceptance-metric sign-off and is never excluded to improve a metric.
- **Zero-result metrics** follow §2.2: failure against the defective environment; acceptable
  against the clean environment only with minimum coverage and successful execution.
- **Incomplete benchmark runs** (terminated before finalization, or with missing recorded
  metadata) remain in the results and count as failures; they are not silently dropped.
- **Inconclusive verification outcomes** are excluded from the reproduction denominator but are
  always reported, and count as not confirmed in the candidate confirmation rate. If more than
  10% of a run's candidates are `inconclusive`, the run is flagged unreliable; it stays in the
  results and qualification fails unless the batch still satisfies acceptance criteria without
  excluding it.
- Clean-environment confirmed findings follow the adjudication and remediation rule in §2.2.

---

## 15. Testing strategy

- **Unit:** contracts; SSRF validator (IPv4/IPv6/alternate encodings, redirect chains, rebinding);
  action policy gate; redaction; fingerprinting/dedupe; budget state machine; transition table.
- **Integration:** outbox duplicate delivery and recovery; lease expiry; fencing-token rejection
  of stale writes across runs, journeys, findings, verification attempts, reservations, artifact
  metadata; cancellation (including bounded in-flight interruption); budget exhaustion;
  abandoned reservation recovery; journey claim recovery; idempotent report generation from
  terminal states; artifact withholding; authorization expiry and active-run revocation; daily
  spend limit under concurrent runs; session expiry/logout/CSRF; provider-bound redaction.
- **Recorded-provider tests:** agent loop and verifier logic replayed from fixtures; no tokens
  consumed; never used as discovery evidence.
- **Security suite (automated):** unauthorized navigation, DNS rebinding, prompt injection,
  destructive actions, sensitive evidence leakage, worker crashes, duplicate delivery, stale
  writes, cancellation, budget exhaustion, benchmark-control unreachability, and verification
  that the browser process cannot read inference credentials or reach internal infrastructure
  (enforceable process/network boundary, not merely context isolation).
- **Verification determinism:** replay outcomes are reproduced identically with model assistance
  disabled, proving confirmation never depends on model judgment.
- **End-to-end:** Compose stack against both demo modes; acceptance thresholds asserted for
  release qualification.

---

## 16. Operational readiness

- Health and readiness checks for every service; Compose health gating.
- Structured JSON logging with correlation ids (run, attempt, agent); log scrubbing.
- Database migrations (versioned, forward-only) and a tested backup/restore procedure.
- Artifact retention, size limits, and orphaned-upload cleanup.
- API rate limiting, maximum concurrent runs, daily inference spending limit.
- Abandoned browser process cleanup on worker restart/lease loss.
- Private/invite-only deployment: no anonymous autonomous testing.

---

## 17. Deployment

Single VM, Docker Compose: Caddy → web + API; orchestrator; agent workers (isolated containers);
Postgres; Redis; MinIO (private buckets). `.env.example` documents all configuration. The
authenticated app is deployed independently at `sentinel.fynryx.com`; the marketing page lives
within the existing Fynryx website at `fynryx.com/sentinel`. Source repository remains private.

**Runtime and dependency policy**

- Supported, security-patched versions only; all dependencies pinned (lockfiles) and updated
  through a defined patch cadence. No floating `latest` tags in production images.
- Baseline: Node.js 22 LTS, Next.js 15.x latest patched minor, TypeScript pinned, Python 3.12,
  FastAPI pinned, Playwright pinned with matching browser build, PostgreSQL 16, Redis 7,
  MinIO latest pinned by digest.
- Runtime requirements are documented in `README.md`: Docker Engine + Compose, architecture,
  memory/CPU minimums, and required environment variables. CI verifies lockfile consistency and
  fails on unpinned production dependencies.

---

## 18. Out of scope (scope freeze)

Billing, teams/enterprise IAM, GitHub integration, mobile testing, Logits adapter (interface
only), Kubernetes, Kafka, Temporal, WebSockets, custom model training, public self-serve signup.

No additional product features or infrastructure may be introduced unless required to satisfy an
approved acceptance criterion.

---

## 19. Resolved architectural decisions

1. **Deployment:** single VM, Docker Compose, deployed at `sentinel.fynryx.com`; the marketing
   page lives in the existing Fynryx website. Provider choice and DNS are operational
   prerequisites, not architectural blockers.
2. **Models per role:** configured via environment — `MODEL_EXPLORE`, `MODEL_FUNCTIONAL`,
   `MODEL_VERIFY`. Verification may use a different model. No model is hard-coded.
3. **Configurable execution defaults** (provisional until validated by live evaluation):
   - maximum inference cost per run: **$2.00**;
   - maximum daily inference expenditure: **$20.00**;
   - maximum run duration: **15 minutes**;
   - maximum concurrent runs: **2**;
   - concurrent discovery agents per run: **2**;
   - maximum browser actions per agent: **100**;
   - verification attempts per finding: **2**;
   - maximum execution recovery attempts: **2**;
   - retained defaults: **50 pages per agent** and **30% verification budget reserve**.
   These are engineering defaults, not commercial targets.
4. **Adjudication:** an internal CLI records adjudication outcomes (PTP / NVF / FP / PA) against
   a finding id with reviewer identity and notes. No adjudication UI in the MVP.
5. **Demo-app authentication:** deterministic synthetic test accounts seeded per environment;
   credentials are provided to agents only through the run's authorized target configuration.
6. **Retention:** configurable; defaults — evidence artifacts 30 days; run records, findings and
   reports 90 days; benchmark results and adjudication records 180 days. Historical benchmark
   results are immutable for their retention period (§12).
7. **Logits integration:** deferred. Only the provider interface and capability-detection
   contract are implemented; no adapter ships in the MVP.
8. **Marketing page:** resolved — outside `apps/web`, within the existing Fynryx website.
9. **Thresholds and capacity are provisional:** benchmark thresholds, execution budgets, and
   infrastructure capacity are engineering targets to be validated by implementation and live
   evaluation; changes require a recorded decision.

---

## 20. Implementation gates

1. **Explicit approval of this final specification** (including the independent review
   findings and their resolution).
2. **Explicit approval of the implementation plan** (via `writing-plans`). No coding begins
   until both approvals are recorded.
3. Contracts + data model + reliability mechanics land first, with tests.
4. Agent runtime + verifier against the demo app.
5. Frontend per §13.
6. Benchmark baseline + ≥ 3 live runs per environment.
7. Security/reliability suites green; acceptance criteria evaluated.
8. Demo recording and Logits application.
