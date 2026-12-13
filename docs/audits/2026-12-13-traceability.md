# Phase 2 Traceability Matrix — 40 Findings

Source: `docs/audits/2026-12-13-runtime-audit.md`.
Authoritative task definitions: `docs/superpowers/plans/2026-12-13-fynryx-sentinel-phase-2-runtime-integration.md`.

| ID | Task | WS | Regression test | Gate |
|---|---|---|---|---|
| C1 | P2-1.1, P2-1.5 | E | `test_playwright_engine.py`, `test_browser_boundary.py` | G3, G4 |
| C2 | P2-2.6 | D | `test_worker_consumes_jobs.py` | G3 |
| C3 | P2-3.1 | C | `test_dispatcher.py` | G3 |
| C4 | P2-2.1 | D | `test_agent_context.py` | G3 |
| C5 | P2-3.3 | F | `test_verifier_worker.py` | G3 |
| C6 | P2-2.4, P2-3.3 | D/F | `test_persistence.py` | G3 |
| C7 | P2-5.1–5.4 | H | live E2E specs | G5 |
| C8 | P2-4.1 | G | 15 defect + clean tests | G3, G7 |
| C9 | P2-0.6 | B | `test_auth_verify.py` | G2, G4 |
| C10 | P2-3.5 | B/C | `test_artifact_content.py` | G3 |
| H1 | P2-2.1, P2-3.2 | C/D | `test_budget_enforcement.py`, `test_cancellation.py` | G3, G4 |
| H2 | P2-1.2, P2-1.4 | E | `test_engine_network_policy.py`, `test_tool_policy.py` | G3, G4 |
| H3 | P2-3.4 | C | `test_finalizer.py` | G3 |
| H4 | P2-5.2 | H | `test_progress.spec.ts` | G5 |
| H5 | P2-0.7 | B | `test_seed.py` | G2 |
| H6 | P2-6.2 | I | qualification evidence | G7 |
| H7 | P2-VS.1, P2-6.3 | all | `test_vertical_slice.py` | G3, G4 |
| H8 | P2-0.3, P2-6.3 | I | `test_compose_boot.py` | G2 |
| H9 | P2-0.8 | B | `test_rate_limit.py` | G4 |
| H10 | P2-2.1, P2-3.2 | C/D | `test_cancellation.py` | G3 |
| H11 | P2-2.1 | D | `test_heartbeat.py` | G3 |
| H12 | P2-2.4 | D | `test_finding_merge.py` | G3 |
| H13 | P2-0.9 | I | `test_logging.py` | G4 |
| H14 | P2-0.10 | I | `test_pinned_images.py` | G2 |
| H15 | P2-0.11 | I | `test_backup_restore.py` | G11 |
| H16 | P2-5.1 | H | `tsc`, live E2E | G5 |
| M1 | P2-0.5 | A/C | `test_shared_outbox.py` | G1 |
| M2 | P2-0.5 | A/C | `test_shared_leases.py` | G1 |
| M3 | P2-0.6 | B | `test_session_revoke.py` | G4 |
| M4 | P2-3.4 | B/C | `test_report_export.py` | G5 |
| M5 | P2-4.2 | G | `test_benchmark_isolation.py` | G4 |
| M6 | P2-4.2 | G | `test_benchmark_isolation.py` | G4 |
| M7 | P2-3.2 | C | `test_transitions.py` | G3 |
| M8 | P2-0.12 | I | `test_worker_health.py` | G2 |
| M9 | P2-0.13 | G/I | `test_benchmark_immutability.py` | G7 |
| M10 | P2-0.8 | B | `test_admission.py` | G4 |
| M11 | P2-5.1 | B/H | `test_openapi.py` | G5 |
| M12 | P2-VS.1 | all | `test_vertical_slice.py` | G3 |
| M13 | P2-6.1 | I | `tests/live/test_provider_smoke.py` | G6 |
| M14 | P2-6.2 | I | `docs/qualification/*` | G7–G9 |

## Completeness check

- Critical: 10/10
- High: 16/16
- Medium: 14/14
- Total: 40/40

A finding is only closed when its regression test runs against production behavior and its gate
evidence is committed. Unit-only tests do not close a finding.
