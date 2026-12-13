# External Independent Review — 2026-12-13

**Subject:** `docs/superpowers/specs/2026-12-13-fynryx-sentinel-mvp-design.md` (revised, 769 lines)
**Reviewer:** External independent reviewer (not the specification author)
**Independence:** Not waived. The reviewer was not the author of the specification.
**Verdict:** Architecture approved; specification **conditionally approved** subject to the
corrections below.

## Approved areas

- Architecture and service boundaries
- Agent runtime and verification approach
- Security model
- Frontend direction
- MVP scope (frozen; no expansion permitted)

## Corrections required

1. **Restore configurable execution defaults:** $2 max inference per run; $20 max daily
   inference; 15-minute max run duration; 2 max concurrent runs; 2 concurrent discovery agents
   per run; 100 max browser actions per agent; 2 verification attempts per finding; 2 maximum
   execution recovery attempts. Retain 50-page per-agent limit and 30% verification budget
   reserve as configurable defaults.
2. **Restore retention defaults:** evidence artifacts 30 days; run records/findings/reports
   90 days; benchmark results and adjudication records 180 days. Historical benchmark results
   immutable during retention.
3. **Correct zero-result benchmark handling:** zero candidates against the defective environment
   is a discovery failure; zero against the clean environment is acceptable only when minimum
   coverage and successful execution requirements are satisfied. Define those requirements.
4. **Reconcile the database schema:** include users, sessions, daily spending records,
   authorization expiration/revocation fields, authorized target references on runs, persistent
   adjudication records, artifact expiration and content type, and evidence completeness status.
5. **Separate verification status, evidence completeness, and release-eligible confirmation.**
   Calculate evidence completeness across all successfully reproduced findings. Temporary
   artifact-loading failures or normal retention expiry must not retroactively change historical
   benchmark results.
6. **Prevent benchmark selection bias:** predetermine the qualification batch; preserve every
   attempted run including failed, incomplete and unreliable runs; replacement runs require a
   documented external infrastructure failure; product execution failures remain visible.
7. **Permit deterministic read-only assertions in Observe mode.** Unknown or potentially
   state-changing navigation fails closed regardless of HTTP method.
8. **Verification remains deterministic by default.** Optional model assistance must never
   determine whether a finding is confirmed.
9. **Enforceable browser boundary:** the restricted browser environment must be a process and
   network boundary, not merely a separate Playwright context, validated by automated security
   tests.
10. **Provisional targets:** benchmark thresholds, execution budgets and infrastructure capacity
    are provisional engineering targets until validated by implementation and live evaluation.

## Resolution

All ten corrections were incorporated in place in the specification:

| Correction | Specification location |
|---|---|
| 1 | §19 item 3 |
| 2 | §19 item 6; §12 |
| 3 | §2.2 |
| 4 | §5.1 |
| 5 | §2.2; §12 |
| 6 | §14.4 |
| 7 | §9.1 |
| 8 | §11 |
| 9 | §9; §15 |
| 10 | §2.1; §19 item 9 |

No additional review cycle is required unless a material architectural contradiction is
discovered during planning or implementation.
