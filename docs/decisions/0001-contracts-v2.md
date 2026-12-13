# ADR 0001 — Contracts v2

**Status:** Accepted
**Date:** 2026-12-13
**Context:** Phase 2 needs contracts for orchestration jobs, run progress, artifact uploads, and
agent events. Contracts v1 was frozen and must not be silently mutated.

## Decision

Add the following definitions to `packages/contracts/schemas/contracts.json` and regenerate Python
and TypeScript types:

- `AgentEvent` — ordered run events (`RUN_STATE`, `AGENT_ACTION`, `JOURNEY`, `CANDIDATE`,
  `VERIFICATION`, `ARTIFACT`, `TERMINATION`).
- `RunJob` — durable agent job (`run_id`, `role`, `attempt_id`, `kind`, `payload`).
- `ArtifactUpload` — artifact metadata for storage.
- `RunProgress` — aggregated progress for the frontend.
- `VerificationJob` — candidate verification request with a default of two attempts.

The change is additive; no v1 field changes. Tag the repository `contracts-v2`.

## Consequences

- Services may import the new models only after this ADR.
- Further contract changes require a new ADR and version bump.
- Generated files remain committed; the drift check must pass in CI.
