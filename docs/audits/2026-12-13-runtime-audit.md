# Runtime Audit — 2026-12-13

**Baseline:** `feat/a-contracts` @ `a155705` (34 commits), checkpoint `phase-1-foundation`.
**Scope:** Full repository review against the approved design specification and Phase 1 plan.
**Verdict:** Foundation is substantial and well-tested in isolation, but the core product capability
is not operational. Critical runtime components are missing, and several controls exist only in unit
tests. Full findings, dependencies, and remediation are in
`docs/superpowers/plans/2026-12-13-fynryx-sentinel-phase-2-runtime-integration.md` §1.

## Critical

| ID | Finding | Primary files |
|---|---|---|
| C1 | No production PlaywrightEngine; only interface + fake | `services/agent/browser/` |
| C2 | Agent worker is a no-op | `services/agent/worker.py` |
| C3 | Orchestrator publishes outbox events but never dispatches or claims runs | `services/orchestrator/worker.py` |
| C4 | Agent loop depends on an unimplemented production context | `services/agent/runtime/loop.py` |
| C5 | Verification is never wired into the run lifecycle | `services/agent/verifier/` |
| C6 | Verification attempts, agent executions, transitions, and artifacts are not persisted by runtime | `services/api/db/models.py` |
| C7 | Frontend uses fixture data; no live polling or CSRF | `apps/web/lib/api/client.ts` |
| C8 | Demo app is identical in clean and defective modes | `apps/demo-booking/` |
| C9 | Caddy targets missing `/auth/verify` | `infrastructure/Caddyfile` |
| C10 | Signed artifact URL targets a missing content route; no MinIO upload | `services/api/artifacts/` |

## High

Budget/lease/fencing/cancellation not enforced at runtime; SSRF/policy/redaction not invoked by
production paths; report finalization never invoked; no run-progress API; no target provisioning;
no live benchmark; tests pass without production behavior; Compose never booted; no API rate or
daily limits; workers ignore cancellation; no heartbeat; no evidence merge; no structured logging;
unpinned/unfinished Docker images; missing backup scripts; hand-written client instead of generated.

## Tests that do not exercise production behavior

Agent loop (fake context/provider), browser interface (fake engine), verification (fake page),
benchmark metrics/qualification (fixture batches), frontend (fixture runs/findings), and Docker
boundary tests (currently skip when the image is absent).

## Release impact

Gates G4 (live benchmark) and G7 (demo) cannot pass. G6 (deployment) is only config-tested. A skipped
mandatory security test is not a pass.

## Infrastructure blocker

Host disk is at 100% (≈271 MB free). Rebuilding the browser image (~3.3 GB) and booting the stack
requires ≥15 GB free (25 GB recommended). Only cache cleanup was performed; no volumes, databases,
repository files, or user images were deleted.
