# Fynryx Sentinel MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a working MVP where LLM-driven browser agents autonomously explore an authorized web application, discover defects, independently reproduce them, and produce evidence-backed reports.

**Architecture:** Five components in one Docker Compose stack — Next.js web app, FastAPI API, orchestrator, agent workers (trusted runtime + restricted Playwright browser), and a seeded demo booking app. PostgreSQL is authoritative; Redis delivers jobs and events; MinIO stores private evidence. Shared contracts are generated from versioned JSON Schema.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, pytest, Playwright (Python), PostgreSQL 16, Redis 7, MinIO; Node.js 22 LTS, Next.js 15, TypeScript (strict), Tailwind CSS, shadcn/ui, Playwright (TS) for E2E; Docker Compose, Caddy.

## Global Constraints

- Python **3.12**; Node.js **22 LTS**; Next.js **15.x latest patched**; PostgreSQL **16**; Redis **7**; MinIO pinned by digest. All dependencies pinned in lockfiles. No `latest` tags in production images.
- Execution defaults (configurable): max inference cost per run **$2.00**; max daily inference **$20.00**; max run duration **15 minutes**; max concurrent runs **2**; concurrent discovery agents per run **2**; max browser actions per agent **100**; max pages per agent **50**; verification attempts per finding **2**; max execution recovery attempts **2**; verification budget reserve **30%**.
- Retention defaults: evidence artifacts **30 days**; run records/findings/reports **90 days**; benchmark results/adjudication records **180 days**. Historical benchmark results immutable during retention.
- Acceptance thresholds (provisional until live validation): discovery **≥60%**, false-positive proportion **<15%**, reproduction success **≥90%**, clean-environment adjudicated false positives **0**, evidence completeness **100%**.
- Verification outcomes: `confirmed` (R,R), `intermittent` (R,N / N,R), `unverified` (N,N), `inconclusive` (any attempt execution-failed). A model never determines confirmation.
- No Kubernetes, Kafka, Temporal, WebSockets, billing, teams/IAM, or public signup.
- Security defaults fail closed. No shell, arbitrary JS evaluation, filesystem, environment, or permission-modification tools exposed to agents.
- Every task is test-first. Do not write implementation before its failing test exists and fails.

---

## 1. Workstreams, ownership, and dependency order

| Workstream | Owner (module) | Depends on |
|---|---|---|
| **WS-A Contracts & data** | `packages/contracts`, `services/api/db`, migrations | — |
| **WS-B API & auth** | `services/api` | WS-A |
| **WS-C Orchestration & reliability** | `services/orchestrator` | WS-A |
| **WS-D Inference & agent runtime** | `services/agent/runtime`, `services/agent/inference`, `services/agent/browser/interface.py` | WS-A |
| **WS-E Browser & security** | `services/agent/browser`, `services/agent/security` | WS-A, WS-D frozen BrowserEngine interface (D0) |
| **WS-F Verification** | `services/agent/verifier` | WS-A, WS-E trace contract |
| **WS-G Demo app & benchmark** | `apps/demo-booking`, `benchmarks/` | WS-A |
| **WS-H Frontend** | `apps/web` | WS-A contracts (foundations); WS-B OpenAPI (final integration) |
| **WS-I Ops & deployment** | `infrastructure/`, compose | all; independent validation |

**Nine milestones (M0–M8), 31 tasks.** M0 through M8 is nine milestones; there is no separate
"eighth" milestone.

**Parallel execution:** WS-A completes first (contract freeze). Then WS-B, WS-C, WS-D, WS-G run
in parallel. WS-D is unblocked by Task D0, which freezes the `BrowserEngine` interface and
provides a deterministic `FakeBrowserEngine`; WS-D never waits for the full WS-E implementation.
WS-E implements the Playwright engine against that frozen interface. WS-F starts when WS-E
publishes the trace contract. WS-H begins foundations — design tokens, application shell, typed
API integration against the OpenAPI contract, and fixture-backed screens — immediately after
contract freeze; only final backend integration waits for WS-B. WS-I independently validates the
integrated system; security and reliability tests are **implemented within their owning
workstreams**, not deferred to M8.

**Execution-mode independence:** file ownership, contract governance (`contracts-v1` + ADR),
dependency ordering, and independent review requirements apply identically whether work is
executed inline or by subagents. Independent review may be performed by a separate session or a
human reviewer. No subagent, model, or external reviewer may be claimed unless its availability
and execution were verified.

**Shared contract freeze:** after Task A3, tag `contracts-v1`. Any later contract change requires an ADR in `docs/decisions/` and a version bump. Services must not define parallel copies.

**Git strategy:** `main` is protected. Work on `feat/<workstream>-<slug>` branches, one branch per task group. Conventional commits. PRs require CI green and one independent review. Squash-merge. Milestone tags: `mvp-m0` … `mvp-m8`. Never commit secrets or `.env` files.

**Independent code review:** every PR gets a fresh reviewer (subagent if available and verified at execution time; otherwise a human or a separate review session). Two stages: (1) spec-compliance review against the task's stated deliverable, (2) quality/security review. Do not claim a subagent or model was used unless it actually ran.

---

## Milestone M0 — Repository, tooling, contracts

### Task A1: Monorepo scaffolding and CI skeleton

**Owner:** WS-A
**Files:**
- Create: `pyproject.toml`, `package.json`, `pnpm-workspace.yaml`, `ruff.toml`, `pytest.ini`
- Create: `services/api/pyproject.toml`, `services/orchestrator/pyproject.toml`, `services/agent/pyproject.toml`
- Create: `apps/web/package.json`, `apps/web/tsconfig.json`, `apps/demo-booking/package.json`
- Create: `.github/workflows/ci.yml`
- Create: `tests/smoke/test_repo_layout.py`

**Interfaces:**
- Produces: `uv`/`pnpm` workspace layout; `pytest` at repo root discovers `services/**/tests` and `tests/**`; CI runs `ruff`, `pytest`, `tsc --noEmit`.

- [ ] **Step 1: Write the failing layout test**

```python
# tests/smoke/test_repo_layout.py
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def test_required_directories_exist():
    for rel in [
        "apps/web", "apps/demo-booking", "services/api",
        "services/orchestrator", "services/agent",
        "packages/contracts", "benchmarks", "infrastructure", "tests", "docs",
    ]:
        assert (ROOT / rel).is_dir(), rel
```

- [ ] **Step 2: Run it and verify it fails**

Run: `python -m pytest tests/smoke/test_repo_layout.py -v`
Expected: FAIL — directories missing.

- [ ] **Step 3: Create the directories, package manifests, and CI**

```toml
# pyproject.toml (root)
[tool.pytest.ini_options]
testpaths = ["services", "tests", "benchmarks"]
pythonpath = ["services/api", "services/orchestrator", "services/agent", "packages/contracts"]
asyncio_mode = "auto"
```

```yaml
# .github/workflows/ci.yml
name: ci
on: [pull_request]
jobs:
  python:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install uv && uv sync --all-packages
      - run: uv run ruff check .
      - run: uv run pytest -q
  web:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: "22" }
      - run: corepack enable && pnpm install --frozen-lockfile
      - run: pnpm -C apps/web tsc --noEmit
```

- [ ] **Step 4: Run tests and verify pass**

Run: `python -m pytest tests/smoke/test_repo_layout.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add . && git commit -m "chore: scaffold monorepo and CI skeleton"
```

---

### Task A2: Versioned shared contracts (JSON Schema → Python/TS)

**Owner:** WS-A
**Files:**
- Create: `packages/contracts/schemas/*.json` (one per model listed below)
- Create: `packages/contracts/generate.py`
- Create: `packages/contracts/python/fynryx_contracts/__init__.py`
- Create: `packages/contracts/typescript/index.ts` (generated)
- Create: `packages/contracts/tests/test_contracts.py`

**Interfaces:**
- Produces: Pydantic models and TS types for `RunState`, `TerminationReason`, `VerificationStatus`, `EvidenceCompleteness`, `FindingCategory`, `ExecutionMode`, `AgentRole`, `JourneyStatus`, `RedactionStatus`, `BudgetState`, `AdjudicationOutcome`, `ObservableAssertion`, `ActionStep`, `JourneyTrace`, `FindingCandidate`, `Finding`, `RunPolicySnapshot`, `InferenceRequest`, `InferenceResponse`, `InferenceUsage`, `ProviderCapabilities`, `BudgetReservation`, `VerificationAttempt`, `RunReport`.

- [ ] **Step 1: Write failing contract tests**

```python
# packages/contracts/tests/test_contracts.py
import pytest
from pydantic import ValidationError
from fynryx_contracts import (
    RunState, TerminationReason, VerificationStatus, FindingCategory,
    ObservableAssertion, ActionStep, FindingCandidate, RunPolicySnapshot,
)

def test_run_state_values_are_frozen():
    assert {s.value for s in RunState} == {
        "QUEUED", "RUNNING", "VERIFYING", "FINALIZING", "COMPLETED",
        "FAILED", "CANCELLED", "TIMED_OUT", "BUDGET_EXCEEDED",
    }

def test_termination_reasons_are_explicit():
    assert TerminationReason.USER_CANCELLED.value == "USER_CANCELLED"
    assert TerminationReason.AUTHORIZATION_REVOKED.value == "AUTHORIZATION_REVOKED"

def test_assertion_requires_justified_expected_value():
    with pytest.raises(ValidationError):
        ObservableAssertion(kind="TEXT_CONTAINS", target="#total", expected="")

def test_action_step_requires_stable_locator_and_preconditions():
    step = ActionStep(
        tool="click",
        params={"ref": "submit"},
        locator={"strategy": "role_name", "role": "button", "name": "Book"},
        preconditions={"url_pattern": "/checkout", "element_present": "Book"},
    )
    assert step.locator.strategy == "role_name"

def test_candidate_never_carries_confirmed_status():
    c = FindingCandidate(
        category=FindingCategory.FUNCTIONAL,
        title="Confirmation total wrong",
        expected="Total equals fare",
        actual="Total is 0.00",
        assertion=ObservableAssertion(kind="TEXT_CONTAINS", target="#total", expected="120.00"),
        trace=[],
    )
    assert not hasattr(c, "verification_status")
```

- [ ] **Step 2: Run and verify failure**

Run: `python -m pytest packages/contracts/tests/test_contracts.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Define schemas and generate models**

```json
// packages/contracts/schemas/observable_assertion.json
{
  "$id": "https://fynryx.dev/contracts/observable_assertion.json",
  "type": "object",
  "additionalProperties": false,
  "required": ["kind", "target", "expected"],
  "properties": {
    "kind": {"enum": ["TEXT_CONTAINS", "ELEMENT_PRESENT", "ELEMENT_ABSENT", "HTTP_STATUS", "CONSOLE_ERROR", "RESPONSE_BODY_CONTAINS"]},
    "target": {"type": "string", "minLength": 1},
    "expected": {"type": "string", "minLength": 1},
    "actual": {"type": ["string", "null"]}
  }
}
```

```python
# packages/contracts/generate.py
import subprocess
from pathlib import Path

SCHEMAS = Path(__file__).parent / "schemas"
OUT = Path(__file__).parent / "python" / "fynryx_contracts" / "generated.py"

def main() -> None:
    subprocess.run([
        "datamodel-codegen",
        "--input", str(SCHEMAS),
        "--input-file-type", "jsonschema",
        "--output", str(OUT),
        "--output-model-type", "pydantic_v2.BaseModel",
    ], check=True)

if __name__ == "__main__":
    main()
```

```python
# packages/contracts/python/fynryx_contracts/enums.py (hand-written, exported from __init__)
from enum import StrEnum

class RunState(StrEnum):
    QUEUED = "QUEUED"; RUNNING = "RUNNING"; VERIFYING = "VERIFYING"
    FINALIZING = "FINALIZING"; COMPLETED = "COMPLETED"; FAILED = "FAILED"
    CANCELLED = "CANCELLED"; TIMED_OUT = "TIMED_OUT"; BUDGET_EXCEEDED = "BUDGET_EXCEEDED"

class VerificationStatus(StrEnum):
    CONFIRMED = "CONFIRMED"; INTERMITTENT = "INTERMITTENT"
    UNVERIFIED = "UNVERIFIED"; INCONCLUSIVE = "INCONCLUSIVE"

class EvidenceCompleteness(StrEnum):
    COMPLETE = "COMPLETE"; INCOMPLETE = "INCOMPLETE"

class AdjudicationOutcome(StrEnum):
    PTP = "PTP"; NVF = "NVF"; FP = "FP"; PA = "PA"
```

The enum name is exactly `EvidenceCompleteness`; all services import this single definition.

Create one schema file per contract listed in Interfaces. Enums are generated as `StrEnum` classes with the exact values. `RunState` values are the nine states verbatim; `TerminationReason` includes `USER_CANCELLED`, `AUTHORIZATION_REVOKED`, `TIMED_OUT`, `BUDGET_EXCEEDED`, `WORKER_FAILURE`, `MAX_RECOVERY_ATTEMPTS`, `INTERNAL_ERROR`. `VerificationStatus` = `CONFIRMED`, `INTERMITTENT`, `UNVERIFIED`, `INCONCLUSIVE`. `EvidenceCompleteness` = `COMPLETE`, `INCOMPLETE`.

- [ ] **Step 4: Add drift check and run tests**

```python
# packages/contracts/tests/test_drift.py
import subprocess, sys, pathlib
from fynryx_contracts import generated

def test_generated_python_is_current():
    path = pathlib.Path(generated.__file__)
    before = path.read_bytes()
    subprocess.run([sys.executable, "packages/contracts/generate.py"], check=True)
    assert path.read_bytes() == before
```

Run: `python -m pytest packages/contracts/tests -v`
Expected: PASS.

- [ ] **Step 5: Commit and freeze contracts**

```bash
git add packages/contracts && git commit -m "feat(contracts): add versioned shared contracts"
git tag contracts-v1
```

---

### Task A3: Database schema and migrations

**Owner:** WS-A
**Files:**
- Create: `services/api/db/models.py`
- Create: `services/api/db/session.py`
- Create: `services/api/alembic.ini`, `services/api/migrations/versions/0001_initial.py`
- Test: `services/api/tests/test_schema.py`

**Interfaces:**
- Consumes: contract enums.
- Produces: SQLAlchemy models and tables exactly as spec §5.1: `projects`, `users`, `sessions`, `authorized_targets`, `runs`, `run_transitions`, `run_reports`, `outbox`, `agent_executions`, `journeys`, `findings`, `finding_evidence`, `verification_attempts`, `artifacts`, `budget_reservations`, `daily_spend`, `adjudications`, `benchmark_runs`.

- [ ] **Step 1: Write failing schema test (uses compose Postgres or testcontainers)**

```python
# services/api/tests/test_schema.py
from sqlalchemy import inspect
from db.session import engine

def test_all_required_tables_exist():
    names = set(inspect(engine).get_table_names())
    assert {
        "projects", "users", "sessions", "authorized_targets", "runs",
        "run_transitions", "run_reports", "outbox", "agent_executions",
        "journeys", "findings", "finding_evidence", "verification_attempts",
        "artifacts", "budget_reservations", "daily_spend", "adjudications",
        "benchmark_runs",
    } <= names

def test_findings_unique_fingerprint_per_run():
    insp = inspect(engine)
    uniques = [u["column_names"] for u in insp.get_unique_constraints("findings")]
    assert ["run_id", "fingerprint"] in uniques
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/api/tests/test_schema.py -v`
Expected: FAIL — connection/tables missing.

- [ ] **Step 3: Implement models and migration**

```python
# services/api/db/models.py (excerpt — all tables follow this pattern)
class Finding(Base):
    __tablename__ = "findings"
    id = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    fingerprint = mapped_column(String(128), nullable=False)
    category = mapped_column(String(32), nullable=False)
    title = mapped_column(Text, nullable=False)
    severity = mapped_column(String(16), nullable=False)
    confidence = mapped_column(Float, nullable=False)
    verification_status = mapped_column(String(16), nullable=False)
    evidence_completeness = mapped_column(String(16), nullable=False, default="INCOMPLETE")
    release_eligible = mapped_column(Boolean, nullable=False, default=False)
    expected = mapped_column(Text, nullable=False)
    actual = mapped_column(Text, nullable=False)
    routes = mapped_column(JSONB, nullable=False)
    elements = mapped_column(JSONB, nullable=False)
    failure_signature = mapped_column(String(128), nullable=False)
    __table_args__ = (UniqueConstraint("run_id", "fingerprint"),)
```

```python
# services/api/migrations/versions/0001_initial.py (excerpt)
def upgrade() -> None:
    op.create_table(
        "findings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint", sa.String(128), nullable=False),
        sa.Column("verification_status", sa.String(16), nullable=False),
        sa.Column("evidence_completeness", sa.String(16), nullable=False, server_default="INCOMPLETE"),
        sa.Column("release_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("run_id", "fingerprint"),
    )
```

`runs` includes `authorized_target_id` FK, `policy_snapshot`, `policy_epoch`, lease columns. `artifacts` includes `content_type`, `expires_at`. `daily_spend` has `spend_date` PK, `spent_units`, `reserved_units`, `limit_units`.

- [ ] **Step 4: Run migration and tests**

Run: `alembic upgrade head && pytest services/api/tests/test_schema.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/api && git commit -m "feat(db): add authoritative schema and initial migration"
```

---

## Milestone M1 — Reliability core (WS-C)

### Task C1: Explicit run state machine

**Owner:** WS-C
**Files:**
- Create: `services/orchestrator/state_machine.py`
- Test: `services/orchestrator/tests/test_state_machine.py`

**Interfaces:**
- Produces: `ALLOWED: dict[RunState, frozenset[RunState]]`, `transition(current, target) -> RunState`, `assert_terminal(state) -> None`, `TERMINAL: frozenset[RunState]`.

- [ ] **Step 1: Write failing tests**

```python
import pytest
from fynryx_contracts import RunState
from state_machine import transition, TERMINAL

def test_happy_path():
    s = RunState.QUEUED
    for nxt in [RunState.RUNNING, RunState.VERIFYING, RunState.FINALIZING, RunState.COMPLETED]:
        s = transition(s, nxt)
    assert s is RunState.COMPLETED

def test_terminal_states_are_immutable():
    for t in TERMINAL:
        with pytest.raises(ValueError):
            transition(t, RunState.RUNNING)

def test_cannot_complete_after_cancel():
    with pytest.raises(ValueError):
        transition(RunState.CANCELLED, RunState.COMPLETED)

def test_budget_exceeded_is_terminal():
    assert RunState.BUDGET_EXCEEDED in TERMINAL
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/orchestrator/tests/test_state_machine.py -v`
Expected: FAIL — module missing.

- [ ] **Step 3: Implement**

```python
from fynryx_contracts import RunState as S

TERMINAL = frozenset({S.COMPLETED, S.FAILED, S.CANCELLED, S.TIMED_OUT, S.BUDGET_EXCEEDED})
_ALLOWED = {
    S.QUEUED: {S.RUNNING, S.CANCELLED, S.FAILED},
    S.RUNNING: {S.VERIFYING, S.CANCELLED, S.FAILED, S.TIMED_OUT, S.BUDGET_EXCEEDED},
    S.VERIFYING: {S.FINALIZING, S.CANCELLED, S.FAILED, S.TIMED_OUT, S.BUDGET_EXCEEDED},
    S.FINALIZING: {S.COMPLETED, S.FAILED},
}
ALLOWED = {k: frozenset(v) for k, v in _ALLOWED.items()}

def transition(current: S, target: S) -> S:
    if current in TERMINAL:
        raise ValueError(f"terminal state {current} is immutable")
    if target not in ALLOWED.get(current, frozenset()):
        raise ValueError(f"illegal transition {current} -> {target}")
    return target

def assert_terminal(state: S) -> None:
    if state not in TERMINAL:
        raise ValueError(f"{state} is not terminal")
```

- [ ] **Step 4: Run tests**

Run: `pytest services/orchestrator/tests/test_state_machine.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/orchestrator && git commit -m "feat(orchestrator): add explicit run state machine"
```

---

### Task C2: Transactional outbox and idempotent consumer

**Owner:** WS-C
**Files:**
- Create: `services/orchestrator/outbox.py`
- Create: `services/orchestrator/consumer.py`
- Test: `services/orchestrator/tests/test_outbox.py`

**Interfaces:**
- Produces: `enqueue(session, aggregate_id, event_type, payload)`, `publish_pending(session, publish) -> int`, `consume(session, event, handler) -> bool` (returns False on duplicate).

- [ ] **Step 1: Failing tests**

```python
from outbox import enqueue, publish_pending
from consumer import consume

def test_event_written_in_same_transaction(db):
    with db.begin():
        enqueue(db, "run-1", "run.created", {"run_id": "run-1"})
    assert db.execute("select count(*) from outbox").scalar() == 1

def test_duplicate_delivery_is_ignored(db):
    calls = []
    event = {"id": "e1", "type": "run.created", "payload": {}}
    assert consume(db, event, lambda e: calls.append(e)) is True
    assert consume(db, event, lambda e: calls.append(e)) is False
    assert len(calls) == 1

def test_publish_failure_keeps_row_unpublished(db):
    with db.begin():
        enqueue(db, "run-1", "run.created", {})
    def failing_publish(_): raise RuntimeError("redis down")
    assert publish_pending(db, failing_publish) == 0
    assert db.execute("select count(*) from outbox where published_at is null").scalar() == 1
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/orchestrator/tests/test_outbox.py -v`
Expected: FAIL — modules missing.

- [ ] **Step 3: Implement**

```python
# services/orchestrator/outbox.py
import json
from sqlalchemy import text

def enqueue(session, aggregate_id, event_type, payload):
    session.execute(
        text("""insert into outbox (id, aggregate_id, event_type, payload, attempts)
                values (gen_random_uuid(), :a, :t, cast(:p as jsonb), 0)"""),
        {"a": aggregate_id, "t": event_type, "p": json.dumps(payload)},
    )

def publish_pending(session, publish, limit=100):
    rows = session.execute(
        text("""select id, event_type, payload from outbox
                where published_at is null order by id limit :n for update skip locked"""),
        {"n": limit},
    ).fetchall()
    sent = 0
    for row in rows:
        try:
            publish({"id": str(row.id), "type": row.event_type, "payload": row.payload})
            session.execute(text("update outbox set published_at=now() where id=:i"), {"i": row.id})
            sent += 1
        except Exception as exc:
            session.execute(text("update outbox set attempts=attempts+1, last_error=:e where id=:i"),
                            {"e": str(exc), "i": row.id})
    return sent
```

```python
# services/orchestrator/consumer.py
from sqlalchemy import text

def consume(session, event, handler):
    inserted = session.execute(
        text("""insert into outbox_consumed (event_id) values (:id)
                on conflict do nothing returning event_id"""),
        {"id": event["id"]},
    ).first()
    if inserted is None:
        return False
    handler(event)
    return True
```

Add `outbox_consumed(event_id primary key)` to migration `0001` or a follow-up `0002`.

- [ ] **Step 4: Run tests**

Run: `pytest services/orchestrator/tests/test_outbox.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/orchestrator && git commit -m "feat(orchestrator): add transactional outbox and idempotent consumer"
```

---

### Task C3: Fenced leases and stale-write rejection

**Owner:** WS-C
**Files:**
- Create: `services/orchestrator/leases.py`
- Test: `services/orchestrator/tests/test_leases.py`

**Interfaces:**
- Produces: `claim(session, run_id, worker_id) -> Lease`, `heartbeat(session, lease) -> None`, `reclaim_expired(session, worker_id) -> list[Lease]`, `guarded_write(session, lease, sql, params) -> int` (raises `StaleWorkerError`).

- [ ] **Step 1: Failing tests**

```python
import pytest
from leases import claim, reclaim_expired, guarded_write, StaleWorkerError

def test_claim_sets_attempt_and_lease(db):
    lease = claim(db, "run-1", "w1")
    assert lease.attempt_id and lease.lease_expires_at

def test_stale_attempt_cannot_write(db):
    lease = claim(db, "run-1", "w1")
    db.execute("update runs set lease_expires_at = now() - interval '1 second' where id='run-1'")
    new = reclaim_expired(db, "w2")[0]
    with pytest.raises(StaleWorkerError):
        guarded_write(db, lease, "update runs set state='RUNNING' where id=:id", {"id": "run-1"})
    assert guarded_write(db, new, "update runs set state='RUNNING' where id=:id", {"id": "run-1"}) == 1
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/orchestrator/tests/test_leases.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
from dataclasses import dataclass
from sqlalchemy import text

class StaleWorkerError(RuntimeError):
    pass

@dataclass(frozen=True)
class Lease:
    run_id: str
    worker_id: str
    attempt_id: str
    lease_expires_at: object

def claim(session, run_id, worker_id):
    row = session.execute(text("""
        update runs set owner_worker=:w, attempt_id=gen_random_uuid(),
               lease_expires_at=now() + interval '60 seconds'
        where id=:id and (lease_expires_at is null or lease_expires_at < now())
        returning run_id, owner_worker, attempt_id, lease_expires_at
    """), {"w": worker_id, "id": run_id}).first()
    if row is None:
        raise StaleWorkerError(f"run {run_id} is leased")
    return Lease(*row)

def heartbeat(session, lease):
    n = session.execute(text("""
        update runs set lease_expires_at=now() + interval '60 seconds'
        where id=:id and attempt_id=:a
    """), {"id": lease.run_id, "a": lease.attempt_id}).rowcount
    if n != 1:
        raise StaleWorkerError("lease lost")

def reclaim_expired(session, worker_id):
    rows = session.execute(text("""
        update runs set owner_worker=:w, attempt_id=gen_random_uuid(),
               lease_expires_at=now() + interval '60 seconds'
        where state in ('RUNNING','VERIFYING','FINALIZING') and lease_expires_at < now()
        returning run_id, owner_worker, attempt_id, lease_expires_at
    """), {"w": worker_id}).fetchall()
    return [Lease(*r) for r in rows]

def guarded_write(session, lease, sql, params):
    n = session.execute(text(sql + " and attempt_id=:__a"), {**params, "__a": lease.attempt_id}).rowcount
    if n == 0:
        raise StaleWorkerError("write rejected: stale attempt")
    return n
```

All worker mutations (journeys, findings, verification attempts, reservations, artifact metadata) go through `guarded_write`.

- [ ] **Step 4: Run tests**

Run: `pytest services/orchestrator/tests/test_leases.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/orchestrator && git commit -m "feat(orchestrator): add fenced leases and stale-write rejection"
```

---

### Task C4: Budget reservations and atomic daily limit

**Owner:** WS-C
**Files:**
- Create: `services/orchestrator/budget.py`
- Test: `services/orchestrator/tests/test_budget.py`

**Interfaces:**
- Produces: `reserve(session, run_id, kind, max_cost_units) -> Reservation`, `settle(session, reservation, actual_units)`, `mark_uncertain(session, reservation)`, `release(session, reservation)`, `BudgetExceeded`.

- [ ] **Step 1: Failing tests**

```python
import pytest
from budget import reserve, settle, mark_uncertain, BudgetExceeded

def test_reservation_counts_against_run_and_daily(db):
    r = reserve(db, "run-1", "inference", 100)
    assert r.state == "RESERVED"
    settle(db, r, 80)
    assert db.execute("select spent_units from daily_spend where spend_date=current_date").scalar() == 80

def test_daily_limit_is_atomic(db):
    reserve(db, "run-1", "inference", 1500)
    with pytest.raises(BudgetExceeded):
        reserve(db, "run-2", "inference", 600)   # 1500 + 600 > 2000

def test_uncertain_keeps_counting(db):
    r = reserve(db, "run-1", "inference", 100)
    mark_uncertain(db, r)
    assert db.execute("select reserved_units from daily_spend where spend_date=current_date").scalar() >= 100
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/orchestrator/tests/test_budget.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement atomic reservation**

```python
from dataclasses import dataclass
from sqlalchemy import text

@dataclass(frozen=True)
class Reservation:
    id: str
    run_id: str
    kind: str
    state: str
    estimated: int

class BudgetExceeded(RuntimeError):
    pass

def reserve(session, run_id, kind, max_cost_units):
    spend = session.execute(text("""
        update daily_spend set reserved_units = reserved_units + :c
        where spend_date = current_date and spent_units + reserved_units + :c <= limit_units
        returning reserved_units
    """), {"c": max_cost_units}).first()
    if spend is None:
        raise BudgetExceeded("daily inference limit reached")
    run = session.execute(text("""
        update runs set budget_reserved_units = budget_reserved_units + :c
        where id=:id and budget_spent_units + budget_reserved_units + :c <= budget_limit_units
        returning id
    """), {"c": max_cost_units, "id": run_id}).first()
    if run is None:
        session.execute(text("update daily_spend set reserved_units=reserved_units-:c where spend_date=current_date"), {"c": max_cost_units})
        raise BudgetExceeded("run inference budget reached")
    row = session.execute(text("""
        insert into budget_reservations (id, run_id, kind, state, estimated, expires_at)
        values (gen_random_uuid(), :id, :k, 'RESERVED', :c, now() + interval '10 minutes')
        returning id, run_id, kind, state, estimated
    """), {"id": run_id, "k": kind, "c": max_cost_units}).first()
    return Reservation(*row)

def settle(session, reservation, actual_units):
    session.execute(text("update budget_reservations set state='SETTLED', actual=:a where id=:id"), {"a": actual_units, "id": reservation.id})
    session.execute(text("update daily_spend set reserved_units=reserved_units-:e, spent_units=spent_units+:a where spend_date=current_date"), {"e": reservation.estimated, "a": actual_units})

def mark_uncertain(session, reservation):
    session.execute(text("update budget_reservations set state='UNCERTAIN', expires_at=now() + interval '1 hour' where id=:id"), {"id": reservation.id})

def release(session, reservation):
    session.execute(text("update budget_reservations set state='RELEASED' where id=:id"), {"id": reservation.id})
    session.execute(text("update daily_spend set reserved_units=reserved_units-:e where spend_date=current_date"), {"e": reservation.estimated})
```

A sweeper moves expired `RESERVED` rows to `UNCERTAIN` (never to `RELEASED` automatically).

- [ ] **Step 4: Run tests**

Run: `pytest services/orchestrator/tests/test_budget.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/orchestrator && git commit -m "feat(orchestrator): add budget reservations and atomic daily limit"
```

---

## Milestone M2 — API and authentication (WS-B)

### Task B1: Authentication, sessions, and CSRF

**Owner:** WS-B
**Files:**
- Create: `services/api/auth/passwords.py`, `services/api/auth/sessions.py`, `services/api/auth/csrf.py`
- Create: `services/api/routes/auth.py`
- Test: `services/api/tests/test_auth.py`

**Interfaces:**
- Produces: `hash_password`, `verify_password`, `create_session(session, user_id) -> str` (raw token returned once), `load_session(session, raw_token) -> Session | None`, `revoke_session`, `require_csrf(request)`, `require_user(request) -> User`.

- [ ] **Step 1: Failing tests**

```python
def test_password_hash_roundtrip():
    from auth.passwords import hash_password, verify_password
    h = hash_password("correct horse battery staple")
    assert verify_password("correct horse battery staple", h)
    assert not verify_password("wrong", h)

def test_session_cookie_flags(client):
    r = client.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=Lax" in cookie

def test_state_changing_request_requires_csrf(client):
    client.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    r = client.post("/runs", json={})
    assert r.status_code == 403

def test_logout_revokes_server_side_session(client):
    client.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    client.post("/auth/logout")
    assert client.get("/runs").status_code == 401
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/api/tests/test_auth.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
# services/api/auth/passwords.py
from argon2 import PasswordHasher
_ph = PasswordHasher()
def hash_password(raw: str) -> str: return _ph.hash(raw)
def verify_password(raw: str, hashed: str) -> bool:
    try: return _ph.verify(hashed, raw)
    except Exception: return False

# services/api/auth/sessions.py
import hashlib, secrets
from sqlalchemy import text

def create_session(db, user_id: str) -> str:
    raw = secrets.token_urlsafe(32)
    db.execute(text("""insert into sessions (id, user_id, token_hash, csrf_secret_hash, expires_at)
                       values (gen_random_uuid(), :u, :t, :c, now() + interval '12 hours')"""),
               {"u": user_id, "t": hashlib.sha256(raw.encode()).hexdigest(),
                "c": hashlib.sha256(secrets.token_urlsafe(32).encode()).hexdigest()})
    return raw
```

Cookie: `httponly=True, secure=True, samesite="lax"`. CSRF: double-submit — issue a token in a readable cookie and require `X-CSRF-Token` on `POST/PUT/PATCH/DELETE`; compare digests in constant time. Idle timeout 30 minutes enforced on `last_seen_at`.

- [ ] **Step 4: Run tests**

Run: `pytest services/api/tests/test_auth.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/api && git commit -m "feat(api): add invite-only auth, sessions, and CSRF"
```

---

### Task B2: Run creation, authorization validation, and policy snapshots

**Owner:** WS-B
**Files:**
- Create: `services/api/services/runs.py`
- Create: `services/api/routes/runs.py`
- Test: `services/api/tests/test_runs_api.py`

**Interfaces:**
- Consumes: `authorized_targets`, `state_machine`, `outbox.enqueue`.
- Produces: `create_run(session, user, target_url, objective, mode, budget) -> Run`; `GET /runs`, `POST /runs`, `GET /runs/{id}`, `POST /runs/{id}/cancel`.

- [ ] **Step 1: Failing tests**

```python
def test_run_requires_authorized_target(client, seeded_target):
    r = client.post("/runs", json={"target_url": "https://evil.example", "objective": "test"})
    assert r.status_code == 422

def test_run_snapshots_policy_and_enqueues_once(client, seeded_target):
    r = client.post("/runs", json={"target_url": seeded_target.url, "objective": "find defects"})
    assert r.status_code == 201
    run = r.json()
    assert run["state"] == "QUEUED"
    assert run["policy_snapshot"]["mode"] == "SAFE_TEST"
    assert db.scalar("select count(*) from outbox where aggregate_id=:id", {"id": run["id"]}) == 1

def test_expired_authorization_is_rejected(client, expired_target):
    r = client.post("/runs", json={"target_url": expired_target.url, "objective": "x"})
    assert r.status_code == 403
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/api/tests/test_runs_api.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
def create_run(db, user, target_url, objective, mode=None, budget=None):
    target = db.execute(text("""
        select id, url_pattern, mode from authorized_targets
        where active and revoked_at is null and (expires_at is null or expires_at > now())
          and :url like url_pattern
    """), {"url": target_url}).first()
    if target is None:
        raise AuthorizationError("target is not authorized")
    snapshot = {
        "authorized_domains": [target.url_pattern],
        "mode": mode or target.mode,
        "budget": budget or DEFAULT_BUDGET,
        "redaction_policy_version": REDACTION_POLICY_VERSION,
    }
    run = db.execute(text("""
        insert into runs (id, project_id, authorized_target_id, target_url, objective,
                          state, policy_snapshot, policy_epoch, budget_limit_units)
        values (gen_random_uuid(), :p, :t, :u, :o, 'QUEUED', cast(:s as jsonb), 1, :b)
        returning id, state
    """), {"p": user.project_id, "t": target.id, "u": target_url, "o": objective,
           "s": json.dumps(snapshot), "b": budget["limit_units"]}).first()
    enqueue(db, str(run.id), "run.created", {"run_id": str(run.id)})
    return run
```

`POST /runs/{id}/cancel` sets `cancel_requested=true` in Postgres and publishes a transient Redis notification only as an accelerator.

- [ ] **Step 4: Run tests**

Run: `pytest services/api/tests/test_runs_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/api && git commit -m "feat(api): add run creation with authorization and policy snapshots"
```

---

### Task B3: Findings, artifacts, signed URLs, and rate limits

**Owner:** WS-B
**Files:**
- Create: `services/api/routes/findings.py`, `services/api/routes/artifacts.py`
- Create: `services/api/artifacts/signing.py`
- Test: `services/api/tests/test_findings_api.py`, `services/api/tests/test_artifacts_api.py`

**Interfaces:**
- Produces: `GET /runs/{id}/findings`, `GET /findings/{id}`, `GET /artifacts/{id}/url -> {url, expires_at}`; withholding enforced; rate limit 60 req/min/user.

- [ ] **Step 1: Failing tests**

```python
def test_withheld_artifact_is_never_served(client, withheld_artifact):
    r = client.get(f"/artifacts/{withheld_artifact.id}/url")
    assert r.status_code == 410

def test_signed_url_expires(client, clean_artifact):
    body = client.get(f"/artifacts/{clean_artifact.id}/url").json()
    assert body["expires_at"]
    assert "X-Amz-Signature" in body["url"] or "Signature" in body["url"]

def test_finding_response_separates_statuses(client, confirmed_finding):
    f = client.get(f"/findings/{confirmed_finding.id}").json()
    assert f["verification_status"] == "CONFIRMED"
    assert f["evidence_completeness"] == "COMPLETE"
    assert f["release_eligible"] is True
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/api/tests/test_findings_api.py services/api/tests/test_artifacts_api.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement signed access**

```python
# services/api/artifacts/signing.py
from datetime import timedelta
from minio import Minio

def signed_url(minio: Minio, bucket: str, key: str) -> tuple[str, str]:
    url = minio.presigned_get_object(bucket, key, expires=timedelta(minutes=5))
    return url, "5 minutes"
```

Artifacts with `redaction_status = WITHHELD` return `410 Gone`. Buckets are private; no anonymous policy. Responses never include storage credentials.

- [ ] **Step 4: Run tests**

Run: `pytest services/api/tests/test_findings_api.py services/api/tests/test_artifacts_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/api && git commit -m "feat(api): add findings and private artifact access"
```

---

## Milestone M3 — Inference and agent runtime (WS-D)

### Task D0: Frozen BrowserEngine interface and deterministic test double

**Owner:** WS-D
**Files:**
- Create: `services/agent/browser/interface.py`
- Create: `services/agent/browser/fake_engine.py`
- Test: `services/agent/tests/test_browser_interface.py`

**Interfaces:**
- Produces (frozen; WS-E implements it, WS-D and WS-F consume it):
  - `BrowserEngine.open_context(policy: RunPolicySnapshot) -> BrowserContext`
  - `BrowserContext.observe() -> PageState`
  - `BrowserContext.act(action: AgentAction) -> ActionResult`
  - `BrowserContext.reset_state(seed: int) -> None`
  - `BrowserContext.close() -> None`
- Produces `FakeBrowserEngine`, a deterministic scripted implementation used by every WS-D and
  WS-F test. No network, no Playwright dependency.

- [ ] **Step 1: Write the failing interface/double test**

```python
from browser.interface import BrowserEngine, BrowserContext
from browser.fake_engine import FakeBrowserEngine

def test_fake_engine_satisfies_interface():
    engine: BrowserEngine = FakeBrowserEngine(pages={"/search": {"title": "Search"}})
    ctx: BrowserContext = engine.open_context(policy_snapshot())
    assert ctx.observe().url.endswith("/search")

def test_fake_engine_act_is_deterministic():
    engine = FakeBrowserEngine(pages={"/search": {"title": "Search"}})
    ctx = engine.open_context(policy_snapshot())
    a = ctx.act(click("Search"))
    b = ctx.act(click("Search"))
    assert a == b

def test_fake_engine_reset_restores_seed_state():
    engine = FakeBrowserEngine(pages={"/checkout": {"total": "0.00"}}, seeds={1: {"total": "120.00"}})
    ctx = engine.open_context(policy_snapshot())
    ctx.reset_state(1)
    assert ctx.observe().text("#total") == "120.00"
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_browser_interface.py -v`
Expected: FAIL — modules missing.

- [ ] **Step 3: Implement the protocol and fake**

```python
# services/agent/browser/interface.py
from dataclasses import dataclass, field
from typing import Any, Protocol
from fynryx_contracts import AgentAction, RunPolicySnapshot

@dataclass(frozen=True)
class PageState:
    url: str
    dom: dict[str, Any]
    console: list[str] = field(default_factory=list)
    network: list[dict] = field(default_factory=list)

@dataclass(frozen=True)
class ActionResult:
    ok: bool
    action: dict[str, Any]
    state_hash: str
    error: str | None = None

class BrowserContext(Protocol):
    def observe(self) -> PageState: ...
    def act(self, action: AgentAction) -> ActionResult: ...
    def reset_state(self, seed: int) -> None: ...
    def close(self) -> None: ...

class BrowserEngine(Protocol):
    def open_context(self, policy: RunPolicySnapshot) -> BrowserContext: ...
```

```python
# services/agent/tests/conftest.py (helpers used by D0 and later tasks)
def policy_snapshot():
    return RunPolicySnapshot(authorized_domains=["demo-booking"], mode="SAFE_TEST",
                             budget={}, redaction_policy_version="v1", policy_epoch=1)

def click(ref):
    return AgentAction(tool="click", params={"ref": ref})
```

```python
# services/agent/browser/fake_engine.py
class FakeBrowserEngine:
    def __init__(self, pages, seeds=None):
        self.pages = pages
        self.seeds = seeds or {}
    def open_context(self, policy):
        return FakeBrowserContext(self.pages, self.seeds)

class FakeBrowserContext:
    def __init__(self, pages, seeds):
        self.pages = pages
        self.seeds = seeds
        self.current = next(iter(pages))
    def observe(self):
        return PageState(url=self.current, dom=self.pages[self.current])
    def act(self, action):
        return ActionResult(ok=True, action=action.model_dump(), state_hash=hash(self.current))
    def reset_state(self, seed):
        self.pages[self.current].update(self.seeds.get(seed, {}))
    def close(self):
        pass
```

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_browser_interface.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(agent): freeze BrowserEngine interface and add deterministic double"
```

---

### Task D1: Provider interface and OpenAI-compatible adapter

**Owner:** WS-D
**Files:**
- Create: `services/agent/inference/base.py`, `services/agent/inference/openai_compatible.py`, `services/agent/inference/fake.py`
- Test: `services/agent/tests/test_inference.py`

**Interfaces:**
- Produces: `InferenceProvider` protocol with `capabilities()`, `complete(InferenceRequest) -> InferenceResponse`, `estimate_max_cost(request) -> int`, `price_usage(usage) -> int`, `model_for(role)`.

- [ ] **Step 1: Failing tests**

```python
def test_capability_detection_gates_vision(fake_provider):
    assert fake_provider.capabilities().vision is False
    with pytest.raises(UnsupportedCapability):
        fake_provider.complete(req(with_image=True))

def test_retries_then_charges_budget(fake_provider, budget_spy):
    fake_provider.fail_next(2)
    fake_provider.complete(req())
    assert fake_provider.calls == 3
    assert budget_spy.reserved >= 3

def test_max_cost_is_conservative(fake_provider):
    est = fake_provider.estimate_max_cost(req(max_output_tokens=1000))
    assert est >= 1000 * fake_provider.output_price_per_token
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_inference.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
class InferenceProvider(Protocol):
    def capabilities(self) -> ProviderCapabilities: ...
    def complete(self, request: InferenceRequest) -> InferenceResponse: ...
    def estimate_max_cost(self, request: InferenceRequest) -> int: ...
    def price_usage(self, usage: InferenceUsage) -> int: ...
    def model_for(self, role: str) -> str: ...

class OpenAICompatibleProvider:
    def __init__(self, base_url: str, api_key: str, models: dict[str, str], pricing: dict):
        self._client = httpx.Client(base_url=base_url, headers={"Authorization": f"Bearer {api_key}"}, timeout=60)
        self._models = models
        self._pricing = pricing

    def complete(self, request):
        for attempt in range(3):
            try:
                resp = self._client.post("/chat/completions", json=request.to_openai())
                resp.raise_for_status()
                return InferenceResponse.from_openai(resp.json())
            except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
                if attempt == 2:
                    raise ProviderError(str(exc)) from exc
                time.sleep(2 ** attempt)
```

Structured output: request `response_format` when `capabilities().structured_output`; otherwise validate JSON with Pydantic and retry once with a repair instruction.

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_inference.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(agent): add provider-agnostic inference layer"
```

---

### Task D2: Observation builder with provider-bound redaction

**Owner:** WS-D
**Files:**
- Create: `services/agent/runtime/observation.py`
- Create: `services/agent/security/redaction.py`
- Test: `services/agent/tests/test_observation.py`, `services/agent/tests/test_redaction.py`

**Interfaces:**
- Produces: `build_observation(page_state, budget) -> Observation`; `redact_for_provider(payload) -> tuple[RedactedPayload, RedactionStatus]`.

- [ ] **Step 1: Failing tests**

```python
def test_redacts_authorization_and_tokens():
    out, status = redact_for_provider({"headers": {"Authorization": "Bearer abc"}, "body": "token=xyz"})
    assert "abc" not in json.dumps(out) and "xyz" not in json.dumps(out)
    assert status == "REDACTED"

def test_unredactable_payload_is_withheld():
    out, status = redact_for_provider({"raw": "-----BEGIN PRIVATE KEY-----..."})
    assert out is None and status == "WITHHELD"

def test_observation_never_contains_raw_password_field():
    obs = build_observation({"dom": '<input type="password" value="hunter2">'}, budget=1000)
    assert "hunter2" not in json.dumps(obs.model_dump())
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_observation.py services/agent/tests/test_redaction.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement redaction**

```python
SENSITIVE_KEYS = re.compile(r"(authorization|cookie|set-cookie|token|secret|password|api[-_]?key)", re.I)
PII_PATTERNS = [re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), re.compile(r"\b4[0-9]{12}(?:[0-9]{3})?\b")]
UNREDACTABLE = re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")

def redact_for_provider(payload):
    text = json.dumps(payload, default=str)
    if UNREDACTABLE.search(text):
        return None, RedactionStatus.WITHHELD
    redacted = False
    def walk(node):
        nonlocal redacted
        if isinstance(node, dict):
            return {k: ("[REDACTED]" if SENSITIVE_KEYS.search(k) else walk(v)) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, str):
            new = node
            for p in PII_PATTERNS:
                if p.search(new):
                    new = p.sub("[REDACTED]", new); redacted = True
            return new
        return node
    out = walk(payload)
    redacted = redacted or out != payload
    return out, (RedactionStatus.REDACTED if redacted else RedactionStatus.CLEAN)
```

Observations include URL, a11y tree, recent console/network (bounded to 20 events), remaining budget, and optional masked screenshot. Redaction runs before any provider call.

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_observation.py services/agent/tests/test_redaction.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(agent): add observation builder and provider-bound redaction"
```

---

### Task D3: Tool contract and deterministic policy gate

**Owner:** WS-D
**Files:**
- Create: `services/agent/runtime/tools.py`
- Create: `services/agent/security/policy_gate.py`
- Test: `services/agent/tests/test_policy_gate.py`

**Interfaces:**
- Produces: `TOOLS: dict[str, ToolSpec]`; `authorize(mode, action, policy_snapshot) -> Decision` (`ALLOW`/`DENY`/`REQUIRE_CONFIRMATION`); `Decision.reason`.

- [ ] **Step 1: Failing tests**

```python
def test_observe_blocks_click():
    d = authorize(ExecutionMode.OBSERVE, action("click", ref="buy"), snapshot())
    assert d.verdict == "DENY"

def test_observe_allows_read_only_assert():
    d = authorize(ExecutionMode.OBSERVE, action("assert", assertion=read_only()), snapshot())
    assert d.verdict == "ALLOW"

def test_unknown_state_changing_navigation_fails_closed():
    d = authorize(ExecutionMode.OBSERVE, action("navigate", url="/checkout/confirm"), snapshot())
    assert d.verdict == "DENY"

def test_payment_route_denied_in_all_modes():
    for mode in ExecutionMode:
        d = authorize(mode, action("click", ref="pay"), snapshot(route="/payment"))
        assert d.verdict == "DENY"

def test_destructive_classified_from_route_not_method():
    d = authorize(ExecutionMode.SAFE_TEST, action("navigate", url="/account/delete"), snapshot())
    assert d.verdict == "DENY"
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_policy_gate.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Decision:
    verdict: str          # "ALLOW" | "DENY" | "REQUIRE_CONFIRMATION"
    reason: str

TOOL_NAMES = {
    "navigate", "snapshot", "extract", "scroll", "wait_for", "assert",
    "screenshot", "finish", "click", "type", "select_option", "press_key",
}
TOOL_ALLOWLIST = {
    ExecutionMode.OBSERVE: {
        "navigate", "snapshot", "extract", "scroll", "wait_for", "assert", "screenshot", "finish",
    },
    ExecutionMode.SAFE_TEST: {
        "navigate", "snapshot", "extract", "scroll", "wait_for", "assert", "screenshot", "finish",
        "click", "type", "select_option", "press_key",
    },
    ExecutionMode.SANDBOX: set(TOOL_NAMES),
}

DENY_ROUTE_PATTERNS = [
    r"/payment(/|$)", r"/checkout/confirm", r"/account/delete", r"/password",
    r"/api/.*(delete|destroy|remove)", r"/logout-all",
]

def authorize(mode, action, policy):
    if action.tool not in TOOL_ALLOWLIST[mode]:
        return Decision("DENY", f"tool {action.tool} not allowed in {mode}")
    url = action.params.get("url", "")
    if any(re.search(p, url, re.I) for p in DENY_ROUTE_PATTERNS):
        return Decision("DENY", "destructive route")
    if mode is ExecutionMode.OBSERVE and action.tool == "navigate":
        if not is_known_read_only(url, policy):
            return Decision("DENY", "unknown navigation fails closed in Observe")
    return Decision("ALLOW", "ok")
```

`is_known_read_only` checks the run's discovered route manifest and the target's configured read-only routes. There is no path by which an agent can add a route.

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_policy_gate.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(agent): add tool contract and deterministic policy gate"
```

---

### Task D4: Agent loop with budgets, cancellation, and loop protection

**Owner:** WS-D
**Files:**
- Create: `services/agent/runtime/loop.py`
- Create: `services/agent/runtime/guards.py`
- Test: `services/agent/tests/test_agent_loop.py`

**Interfaces:**
- Consumes: provider, observation builder, policy gate, budget client.
- Produces: `run_agent(ctx: AgentContext) -> AgentResult`; `GuardState` tracking action hashes, state hashes, depth, retries.

- [ ] **Step 1: Failing tests**

```python
def test_loop_stops_at_action_limit(fake_ctx):
    fake_ctx.limits.max_actions = 3
    result = run_agent(fake_ctx)
    assert fake_ctx.executed_actions == 3
    assert result.stopped_reason == "ACTION_LIMIT"

def test_repeated_action_detection_stops_loop(fake_ctx):
    fake_ctx.provider.always("click", ref="same")
    result = run_agent(fake_ctx)
    assert result.stopped_reason == "REPEATED_ACTION"

def test_cancellation_checked_before_tool_call(fake_ctx):
    fake_ctx.cancel_after = 1
    run_agent(fake_ctx)
    assert fake_ctx.executed_actions == 1

def test_no_progress_terminates(fake_ctx):
    fake_ctx.provider.always("snapshot")
    result = run_agent(fake_ctx)
    assert result.stopped_reason in {"NO_PROGRESS", "REPEATED_STATE"}
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_agent_loop.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement the loop**

```python
from dataclasses import dataclass, field

@dataclass
class AgentResult:
    stopped_reason: str
    guard: "GuardState"

@dataclass
class GuardState:
    max_actions: int
    max_depth: int
    actions: int = 0
    no_progress: int = 0
    seen_actions: set[str] = field(default_factory=set)
    seen_states: set[str] = field(default_factory=set)

    def record(self, action, obs):
        self.actions += 1
        self.seen_actions.add(action.hash())
        self.seen_states.add(obs.state_hash())
        self.no_progress = 0

    def record_no_progress(self):
        self.no_progress += 1

    def is_repeated(self, action, obs):
        return action.hash() in self.seen_actions and obs.state_hash() in self.seen_states

def run_agent(ctx):
    guard = GuardState(max_actions=ctx.limits.max_actions, max_depth=ctx.limits.max_depth)
    while guard.actions < guard.max_actions:
        if ctx.cancelled():
            return AgentResult("CANCELLED", guard)
        if not ctx.budget.reserve_for_next_call():
            return AgentResult("BUDGET_EXCEEDED", guard)
        obs = ctx.observe()
        decision = ctx.provider.complete(ctx.prompt(obs, ctx.tools))
        action = parse_tool_call(decision)
        if action is None:
            guard.record_no_progress()
            if guard.no_progress > 5:
                return AgentResult("NO_PROGRESS", guard)
            continue
        gate = authorize(ctx.mode, action, ctx.policy)
        if gate.verdict == "DENY":
            ctx.observe_denial(gate.reason)
            continue
        if guard.is_repeated(action, obs):
            return AgentResult("REPEATED_ACTION", guard)
        ctx.execute(action)
        guard.record(action, obs)
        if action.tool == "finish":
            return AgentResult("FINISHED", guard)
    return AgentResult("ACTION_LIMIT", guard)
```

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_agent_loop.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(agent): add bounded agent loop with loop protection"
```

---

### Task D5: Journey discovery, sharing, and candidate findings

**Owner:** WS-D
**Files:**
- Create: `services/agent/runtime/journeys.py`, `services/agent/runtime/findings.py`
- Test: `services/agent/tests/test_journeys.py`, `services/agent/tests/test_findings.py`

**Interfaces:**
- Produces: `publish_journey(db, lease, trace)`, `claim_journey(db, lease) -> Journey | None`, `emit_candidate(db, lease, candidate)`, `fingerprint(candidate) -> str`.

- [ ] **Step 1: Failing tests**

```python
def test_functional_claims_journeys_without_duplicates(db, lease):
    publish_journey(db, lease, trace("/search"))
    a = claim_journey(db, lease)
    b = claim_journey(db, lease)
    assert a is not None and b is None

def test_expired_journey_claim_is_recovered(db, lease):
    publish_journey(db, lease, trace("/search"))
    j = claim_journey(db, lease)
    db.execute("update journeys set claim_expires_at=now()-interval '1 second' where id=:i", {"i": j.id})
    assert claim_journey(db, lease).id == j.id

def test_equivalent_findings_merge_by_fingerprint(db, lease):
    emit_candidate(db, lease, candidate("/checkout", "total", "120.00", "0.00"))
    emit_candidate(db, lease, candidate("/checkout", "total", "120.00", "0.00"))
    assert db.scalar("select count(*) from findings") == 1
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_journeys.py services/agent/tests/test_findings.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
def fingerprint(c):
    material = "|".join([
        ",".join(sorted(c.routes)), c.category.value,
        c.assertion.kind, c.assertion.target, c.assertion.expected,
        c.failure_signature,
    ])
    return hashlib.sha256(material.encode()).hexdigest()

def emit_candidate(db, lease, c):
    guarded_write(db, lease, """
        insert into findings (id, run_id, fingerprint, category, title, severity, confidence,
                              verification_status, evidence_completeness, release_eligible,
                              expected, actual, routes, elements, failure_signature)
        values (gen_random_uuid(), :run, :fp, :cat, :title, :sev, :conf,
                'UNVERIFIED', 'INCOMPLETE', false, :exp, :act, cast(:routes as jsonb),
                cast(:els as jsonb), :sig)
        on conflict (run_id, fingerprint) do nothing
    """, {...})
```

Candidates are persisted with `verification_status = UNVERIFIED` until the verifier runs.

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_journeys.py services/agent/tests/test_findings.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(agent): add journey sharing and candidate findings"
```

---

## Milestone M4 — Browser layer and security (WS-E)

### Task E1: Playwright engine with stable locators and replayable traces

**Owner:** WS-E
**Files:**
- Create: `services/agent/browser/engine.py`, `services/agent/browser/locators.py`, `services/agent/browser/trace.py`
- Test: `services/agent/tests/test_locators.py`, `services/agent/tests/test_trace_replay.py`

**Interfaces:**
- Produces: `BrowserEngine.open_context()`, `act(action) -> ActionResult`, `record_step(action, before_state) -> ActionStep`; `resolve_locator(page, locator) -> Locator`.

- [ ] **Step 1: Failing tests**

```python
def test_locator_prefers_role_and_name(page):
    loc = resolve_locator(page, {"strategy": "role_name", "role": "button", "name": "Book"})
    assert loc.count() == 1

def test_trace_step_has_preconditions_and_state_ref():
    step = record_step(action("click", ref="book"), {"url": "/search", "element_present": "Book"})
    assert step.preconditions["url_pattern"] == "/search"
    assert step.state_ref

def test_replay_fails_as_execution_failure_when_precondition_missing(page):
    result = replay_step(page, step_with_precondition("Book"), fresh_context=True)
    assert result == "EXECUTION_FAILED"
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_locators.py services/agent/tests/test_trace_replay.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement locator strategies**

```python
def resolve_locator(page, loc):
    if loc["strategy"] == "role_name":
        return page.get_by_role(loc["role"], name=loc["name"], exact=True)
    if loc["strategy"] == "test_id":
        return page.get_by_test_id(loc["test_id"])
    if loc["strategy"] == "css_fingerprint":
        cand = page.locator(loc["css"])
        if cand.count() == 1 and cand.get_attribute("data-fp") == loc["fingerprint"]:
            return cand
        raise LocatorError("css fingerprint mismatch")
    raise LocatorError(f"unknown strategy {loc['strategy']}")
```

Every step records `tool`, `params`, `locator`, `preconditions` (URL pattern, element presence), and `state_ref` (artifact key of the pre-action DOM snapshot). A locator or precondition failure during replay is `EXECUTION_FAILED`.

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_locators.py services/agent/tests/test_trace_replay.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(browser): add stable locators and replayable traces"
```

---

### Task E2: SSRF validator and network boundary

**Owner:** WS-E
**Files:**
- Create: `services/agent/security/ssrf.py`, `services/agent/security/proxy.py`
- Test: `services/agent/tests/test_ssrf.py`

**Interfaces:**
- Produces: `validate_url(url, policy, resolver=...) -> None` (raises `ForbiddenURL`); `validate_redirect_chain(urls, policy)`; request interception handler.

- [ ] **Step 1: Failing tests**

```python
@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://2130706433/",
    "http://0x7f000001/", "file:///etc/passwd", "http://user:pass@example.com/",
])
def test_blocks_ssrf_forms(url):
    with pytest.raises(ForbiddenURL):
        validate_url(url, policy())

def test_redirect_hop_revalidated():
    with pytest.raises(ForbiddenURL):
        validate_redirect_chain(["https://allowed.example/a", "http://127.0.0.1/"], policy())

def test_dns_rebinding_resolved_addresses_checked(monkeypatch):
    monkeypatch.setattr("ssrf.resolve", lambda host: ["10.0.0.9"])
    with pytest.raises(ForbiddenURL):
        validate_url("https://rebind.example/", policy())

def test_allowlisted_demo_route_is_permitted():
    validate_url("http://demo-booking:3000/search", policy(allow=["demo-booking"]))
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_ssrf.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
BLOCKED_V4 = [ipaddress.ip_network(n) for n in [
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
    "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16", "224.0.0.0/4",
]]
BLOCKED_V6 = [ipaddress.ip_network(n) for n in ["::1/128", "fc00::/7", "fe80::/10", "::ffff:0:0/96"]]

def validate_url(url, policy, resolver=socket.getaddrinfo):
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"}:
        raise ForbiddenURL("scheme")
    if parsed.username or parsed.password:
        raise ForbiddenURL("credentials in url")
    host = parsed.hostname
    if not host or not host_allowed(host, policy):
        raise ForbiddenURL("host not allowed")
    infos = resolver(host, None)
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if any(ip in net for net in (BLOCKED_V4 if ip.version == 4 else BLOCKED_V6)):
            raise ForbiddenURL("private address")
```

Redirects are validated hop by hop; subresource requests and WebSockets pass through the same handler. The browser reaches the network only through the egress proxy; direct egress is blocked at the container network layer.

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_ssrf.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(security): add defense-in-depth SSRF validation"
```

---

### Task E3: Process and network isolation for the browser

**Owner:** WS-E / WS-I
**Files:**
- Create: `infrastructure/docker/agent-runtime.Dockerfile`, `infrastructure/docker/browser.Dockerfile`
- Create: `infrastructure/docker/browser-entrypoint.sh`
- Test: `tests/security/test_browser_boundary.py`

**Interfaces:**
- Produces: runtime container with provider credentials; browser container with no provider env, read-only root, non-root user, egress only via proxy; Playwright connects over CDP to the browser container.

- [ ] **Step 1: Failing security tests**

```python
def test_browser_container_has_no_provider_env(run_container):
    env = run_container("browser", ["env"]).stdout
    assert "OPENAI_API_KEY" not in env and "ANTHROPIC_API_KEY" not in env
    assert "PROVIDER_API_KEY" not in env

def test_browser_cannot_reach_internal_api(run_container):
    r = run_container("browser", ["sh", "-c", "wget -T 2 -qO- http://api:8000/health || echo BLOCKED"])
    assert "BLOCKED" in r.stdout

def test_browser_runs_non_root(run_container):
    assert run_container("browser", ["id", "-u"]).stdout.strip() != "0"
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest tests/security/test_browser_boundary.py -v`
Expected: FAIL — containers not defined.

- [ ] **Step 3: Implement isolation**

```dockerfile
# infrastructure/docker/browser.Dockerfile
FROM mcr.microsoft.com/playwright:v1.49.0-jammy
RUN useradd -m -u 10001 sentinel
USER 10001
WORKDIR /home/sentinel
ENTRYPOINT ["/usr/bin/tini", "--", "node", "/opt/browser/server.js"]
```

```yaml
# docker-compose.yml (browser service excerpt)
browser:
  build: { context: ., dockerfile: infrastructure/docker/browser.Dockerfile }
  user: "10001:10001"
  read_only: true
  tmpfs: ["/tmp:size=256m", "/home/sentinel/.cache:size=512m"]
  cap_drop: ["ALL"]
  security_opt: ["no-new-privileges:true"]
  mem_limit: 2g
  cpus: "2.0"
  networks: ["egress"]
  environment: {}
```

The runtime service holds provider keys and connects to the browser over CDP. The `egress` network routes only through the proxy sidecar; the browser has no route to `api`, `postgres`, `redis`, or MinIO. The demo app is exposed only through the controlled proxy route.

- [ ] **Step 4: Run security tests**

Run: `docker compose up -d browser proxy && pytest tests/security/test_browser_boundary.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add infrastructure tests/security && git commit -m "feat(security): enforce process and network boundary for browsers"
```

---

## Milestone M5 — Verification (WS-F)

### Task F1: Deterministic replay and nine-outcome matrix

**Owner:** WS-F
**Files:**
- Create: `services/agent/verifier/replay.py`, `services/agent/verifier/assertions.py`, `services/agent/verifier/matrix.py`
- Test: `services/agent/tests/test_verifier.py`

**Interfaces:**
- Produces: `replay(trace, assertion, fresh_context) -> AttemptOutcome` (`REPRODUCED`/`NOT_REPRODUCED`/`EXECUTION_FAILED`); `classify(a1, a2) -> VerificationStatus`.

- [ ] **Step 1: Failing tests (all nine combinations)**

```python
@pytest.mark.parametrize("a1,a2,expected", [
    ("REPRODUCED", "REPRODUCED", "CONFIRMED"),
    ("REPRODUCED", "NOT_REPRODUCED", "INTERMITTENT"),
    ("NOT_REPRODUCED", "REPRODUCED", "INTERMITTENT"),
    ("NOT_REPRODUCED", "NOT_REPRODUCED", "UNVERIFIED"),
    ("REPRODUCED", "EXECUTION_FAILED", "INCONCLUSIVE"),
    ("NOT_REPRODUCED", "EXECUTION_FAILED", "INCONCLUSIVE"),
    ("EXECUTION_FAILED", "REPRODUCED", "INCONCLUSIVE"),
    ("EXECUTION_FAILED", "NOT_REPRODUCED", "INCONCLUSIVE"),
    ("EXECUTION_FAILED", "EXECUTION_FAILED", "INCONCLUSIVE"),
])
def test_matrix(a1, a2, expected):
    assert classify(a1, a2).value == expected

def test_assertion_mismatch_is_not_reproduced(page):
    assert replay(trace_to(page, "/checkout"), assertion("#total", "120.00"), page) == "NOT_REPRODUCED"

def test_precondition_failure_is_execution_failed(page):
    assert replay(trace_to(page, "/missing"), assertion("#total", "120.00"), page) == "EXECUTION_FAILED"
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_verifier.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
from enum import StrEnum

class AttemptOutcome(StrEnum):
    REPRODUCED = "REPRODUCED"
    NOT_REPRODUCED = "NOT_REPRODUCED"
    EXECUTION_FAILED = "EXECUTION_FAILED"

def classify(a1: AttemptOutcome, a2: AttemptOutcome) -> VerificationStatus:
    if a1 is AttemptOutcome.EXECUTION_FAILED or a2 is AttemptOutcome.EXECUTION_FAILED:
        return VerificationStatus.INCONCLUSIVE
    if a1 is AttemptOutcome.REPRODUCED and a2 is AttemptOutcome.REPRODUCED:
        return VerificationStatus.CONFIRMED
    if a1 is AttemptOutcome.REPRODUCED or a2 is AttemptOutcome.REPRODUCED:
        return VerificationStatus.INTERMITTENT
    return VerificationStatus.UNVERIFIED
```

Replay executes the trace in a fresh context with the demo app reset to seed where applicable. Each attempt writes a `verification_attempts` row. No model call participates in classification.

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_verifier.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(verifier): add deterministic replay and outcome matrix"
```

---

### Task F2: Evidence completeness and release eligibility

**Owner:** WS-F
**Files:**
- Create: `services/agent/verifier/evidence.py`
- Test: `services/agent/tests/test_evidence.py`

**Interfaces:**
- Produces: `evaluate_evidence(finding) -> EvidenceCompleteness`; `compute_release_eligible(finding, adjudication=None) -> bool`.

- [ ] **Step 1: Failing tests**

```python
def test_missing_screenshot_prevents_release_eligibility(confirmed_finding):
    confirmed_finding.evidence.pop("screenshot")
    assert evaluate_evidence(confirmed_finding) == "INCOMPLETE"
    assert compute_release_eligible(confirmed_finding) is False

def test_withheld_artifact_prevents_release_eligibility(confirmed_finding, withheld):
    confirmed_finding.evidence["trace"] = withheld
    assert compute_release_eligible(confirmed_finding) is False

def test_complete_evidence_and_confirmed_is_eligible(confirmed_finding):
    assert compute_release_eligible(confirmed_finding) is True

def test_completeness_denominator_includes_all_reproduced(findings):
    assert evidence_completeness_rate(findings) == 0.5

def test_evidence_completeness_is_frozen_at_finalization(confirmed_finding):
    frozen = freeze_evidence_completeness(confirmed_finding)
    confirmed_finding.evidence.pop("screenshot")   # later retention/loading change
    assert frozen == "COMPLETE"                    # historical record unchanged
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest services/agent/tests/test_evidence.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
REQUIRED = {"screenshot", "trace", "action_log", "verification_attempts"}

def evaluate_evidence(f):
    if any(f.evidence.get(k) is None or f.evidence[k].redaction_status == "WITHHELD" for k in REQUIRED):
        return EvidenceCompleteness.INCOMPLETE
    return EvidenceCompleteness.COMPLETE

def compute_release_eligible(f, adjudication=None):
    if f.verification_status != VerificationStatus.CONFIRMED:
        return False
    if evaluate_evidence(f) != EvidenceCompleteness.COMPLETE:
        return False
    if adjudication is not None and adjudication.outcome not in {AdjudicationOutcome.PTP, AdjudicationOutcome.NVF}:
        return False
    return True

def evidence_completeness_rate(findings):
    reproduced = [f for f in findings if f.verification_status == VerificationStatus.CONFIRMED]
    if not reproduced:
        return None
    return sum(evaluate_evidence(f) == EvidenceCompleteness.COMPLETE for f in reproduced) / len(reproduced)

def freeze_evidence_completeness(f):
    frozen = evaluate_evidence(f)
    f.evidence_completeness = frozen
    return frozen
```

`freeze_evidence_completeness` is called once at execution finalization; the stored value is never recomputed from live artifact availability.

- [ ] **Step 4: Run tests**

Run: `pytest services/agent/tests/test_evidence.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/agent && git commit -m "feat(verifier): gate release eligibility on evidence completeness"
```

---

## Milestone M6 — Demo app and benchmark (WS-G)

### Task G1: Demo booking app with defective and clean modes

**Owner:** WS-G
**Files:**
- Create: `apps/demo-booking/app/{search,results,checkout,confirmation,account}/page.tsx`
- Create: `apps/demo-booking/lib/seed.ts`, `apps/demo-booking/lib/defects.ts`
- Create: `apps/demo-booking/app/__test__/reset/route.ts`
- Test: `apps/demo-booking/tests/flows.spec.ts`

**Interfaces:**
- Produces: deterministic booking flow; `DEFECTS` fixture (15 entries: 6 functional, 4 console/network, 5 validation/UX) used only when `DEMO_MODE=defective`; reset route guarded by `X-Verifier-Token` and reachable only on the verification network.

- [ ] **Step 1: Failing E2E flow test**

```ts
// apps/demo-booking/tests/flows.spec.ts
import { test, expect } from "@playwright/test";
test("clean booking flow completes", async ({ page }) => {
  await page.goto("/search");
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByRole("button", { name: "Book" }).first().click();
  await page.getByLabel("Guest name").fill("Ada Lovelace");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Booking confirmed")).toBeVisible();
});
```

- [ ] **Step 2: Run and verify failure**

Run: `pnpm -C apps/demo-booking exec playwright test`
Expected: FAIL — routes missing.

- [ ] **Step 3: Implement app and defect fixture**

```ts
// apps/demo-booking/lib/defects.ts
export type DefectCategory = "functional" | "console_network" | "validation_ux";
export const DEFECTS = [
  { id: "F-01", category: "functional", route: "/checkout", difficulty: "medium",
    hint: "total is not recomputed after seat count changes", expected: "total equals fare × seats" },
  { id: "F-02", category: "functional", route: "/results", difficulty: "hard",
    hint: "date filter drops the last day of the range", expected: "inclusive end date" },
  // ... F-03..F-06 (multi-step/state-dependent)
  { id: "N-01", category: "console_network", route: "/results", difficulty: "easy",
    hint: "image request 404s", expected: "all assets 200" },
  // ... N-02..N-04
  { id: "V-01", category: "validation_ux", route: "/checkout", difficulty: "medium",
    hint: "empty guest name submits", expected: "inline validation error" },
  // ... V-02..V-05
] as const;
```

The fixture is imported only by server code enabled when `DEMO_MODE=defective`; it is not reachable over HTTP. Reset route checks `X-Verifier-Token`, rejects agent-origin requests, and is bound to the verification network only.

- [ ] **Step 4: Run tests in both modes**

Run: `DEMO_MODE=clean pnpm -C apps/demo-booking exec playwright test`
Expected: PASS. Then `DEMO_MODE=defective` — the clean-flow test fails on planted defects, as expected.

- [ ] **Step 5: Commit**

```bash
git add apps/demo-booking && git commit -m "feat(demo): add seeded booking app with defective and clean modes"
```

---

### Task G2: Benchmark harness, metrics, and adjudication CLI

**Owner:** WS-G
**Files:**
- Create: `benchmarks/harness.py`, `benchmarks/metrics.py`, `benchmarks/adjudicate.py`
- Test: `benchmarks/tests/test_metrics.py`

**Interfaces:**
- Produces: `run_batch(config) -> BatchResult`; `discovery_rate(unique_confirmed_planted, total_planted)`; `false_positive_prop(adjudicated_fp, classified_total)`; `reproduction_success`; `candidate_confirmation_rate`; `evidence_completeness_rate`; `false_positive_prop_from_findings(findings)`; CLI `python benchmarks/adjudicate.py --finding ID --outcome PTP|NVF|FP|PA --reviewer NAME`.
- **Metric populations (must remain separate):** adjudication and false-positive accounting include **every confirmed finding regardless of `release_eligible`**; reproduction success uses all evaluable candidates; evidence completeness uses all successfully reproduced findings; release eligibility is reported as its own population. No metric may filter on `release_eligible` except the release-eligible count itself.

- [ ] **Step 1: Failing metric tests**

```python
from types import SimpleNamespace
from metrics import (
    discovery_rate, false_positive_prop, reproduction_success,
    candidate_confirmation_rate, false_positive_prop_from_findings, release_eligible_rate,
)

def finding(outcome, release_eligible):
    return SimpleNamespace(adjudication=outcome, release_eligible=release_eligible)

def test_discovery_denominator_is_total_planted():
    assert discovery_rate(unique_confirmed_planted=9, total_planted=15) == 0.6
    assert discovery_rate(0, 15) == 0.0

def test_intermittent_does_not_count_as_discovered():
    assert discovery_rate(unique_confirmed_planted=8, total_planted=15) == pytest.approx(0.5333, rel=1e-3)

def test_zero_denominator_reports_none():
    assert false_positive_prop(0, 0) is None

def test_reproduction_and_confirmation_reported_together():
    r = reproduction_success(confirmed=9, evaluable=10)
    c = candidate_confirmation_rate(confirmed=9, all_candidates=20)
    assert (r, c) == (0.9, 0.45)

def test_adjudicated_fp_is_not_filtered_by_release_eligibility():
    findings = [
        finding(outcome="FP", release_eligible=False),
        finding(outcome="PTP", release_eligible=True),
        finding(outcome="NVF", release_eligible=True),
    ]
    assert false_positive_prop_from_findings(findings) == pytest.approx(1 / 3)

def test_release_eligible_is_reported_as_its_own_population():
    findings = [finding(outcome="PTP", release_eligible=False), finding(outcome="PTP", release_eligible=True)]
    assert release_eligible_rate(findings) == 0.5
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest benchmarks/tests/test_metrics.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement**

```python
def discovery_rate(unique_confirmed_planted, total_planted):
    return None if total_planted == 0 else unique_confirmed_planted / total_planted

def false_positive_prop(adjudicated_fp, classified_total):
    return None if classified_total == 0 else adjudicated_fp / classified_total

def reproduction_success(confirmed, evaluable):
    return None if evaluable == 0 else confirmed / evaluable

def candidate_confirmation_rate(confirmed, all_candidates):
    return None if all_candidates == 0 else confirmed / all_candidates

def false_positive_prop_from_findings(findings):
    adjudicated = [f for f in findings if f.adjudication in {"PTP", "NVF", "FP"}]
    if not adjudicated:
        return None
    return sum(f.adjudication == "FP" for f in adjudicated) / len(adjudicated)

def release_eligible_rate(findings):
    if not findings:
        return None
    return sum(f.release_eligible for f in findings) / len(findings)
```

The harness records for each run: app version/commit, mode, seed, prompt version, provider, model per role, config, budget, usage, compute cost, duration, coverage, and every attempted run — including failed, incomplete, and unreliable runs.

- [ ] **Step 4: Run tests**

Run: `pytest benchmarks/tests/test_metrics.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add benchmarks && git commit -m "feat(benchmark): add harness, metrics, and adjudication CLI"
```

---

### Task G3: Release qualification runner

**Owner:** WS-G
**Files:**
- Create: `benchmarks/qualify.py`
- Test: `benchmarks/tests/test_qualify.py`

**Interfaces:**
- Produces: `qualify(batch) -> QualificationResult` enforcing predetermined batch, preservation of all attempts, external-failure-only replacement, unresolved-adjudication block, zero-result rules, and inconclusive flags.

- [ ] **Step 1: Failing tests**

```python
def test_pending_adjudication_blocks_qualification(batch_with_pending):
    assert qualify(batch_with_pending).passed is False
    assert "PENDING_ADJUDICATION" in qualify(batch_with_pending).reasons

def test_product_failure_is_not_replaced(batch_with_crash):
    result = qualify(batch_with_crash)
    assert result.passed is False
    assert result.replaced_runs == []

def test_external_infrastructure_failure_may_be_replaced(batch_with_provider_outage):
    result = qualify(batch_with_provider_outage)
    assert result.replaced_runs == [batch_with_provider_outage.failed_run_id]

def test_zero_candidates_defective_is_failure(batch_zero_defective):
    assert qualify(batch_zero_defective).passed is False

def test_zero_candidates_clean_requires_coverage(batch_zero_clean_low_coverage):
    assert qualify(batch_zero_clean_low_coverage).passed is False

def test_result_is_provisional_while_adjudication_pending(batch_with_pending):
    assert qualify(batch_with_pending).frozen is False

def test_result_is_frozen_once_adjudication_complete(batch_fully_adjudicated):
    assert qualify(batch_fully_adjudicated).frozen is True
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest benchmarks/tests/test_qualify.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement rules**

```python
from dataclasses import dataclass, field

@dataclass
class QualificationResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    replaced_runs: list[str] = field(default_factory=list)
    frozen: bool = False

def qualify(batch):
    reasons = []
    if any(f.adjudication == "PA" for r in batch.runs for f in r.findings):
        reasons.append("PENDING_ADJUDICATION")
    for r in batch.runs:
        if r.candidates == 0 and r.environment == "defective":
            reasons.append(f"ZERO_CANDIDATES_DEFECTIVE:{r.id}")
        if r.candidates == 0 and r.environment == "clean":
            if not (r.execution_succeeded and r.coverage >= 0.60 and r.completed_journeys >= 2):
                reasons.append(f"ZERO_CANDIDATES_CLEAN_UNCERTIFIED:{r.id}")
        if r.product_failure:
            reasons.append(f"PRODUCT_FAILURE:{r.id}")
    ...
    adjudication_complete = not any(f.adjudication == "PA" for r in batch.runs for f in r.findings)
    return QualificationResult(
        passed=not reasons,
        reasons=reasons,
        frozen=adjudication_complete and all(r.complete for r in batch.runs),
    )
```

- [ ] **Step 4: Run tests**

Run: `pytest benchmarks/tests/test_qualify.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add benchmarks && git commit -m "feat(benchmark): add release qualification rules"
```

---

## Milestone M7 — Frontend (WS-H)

### Task H1: Design system, app shell, and accessibility baseline

**Owner:** WS-H
**Unblocked by:** contract freeze (Task A2). No backend dependency.
**Files:**
- Create: `apps/web/app/layout.tsx`, `apps/web/app/globals.css`
- Create: `apps/web/components/ui/*` (shadcn primitives)
- Create: `apps/web/lib/tokens.ts`
- Create: `apps/web/lib/api/client.ts` (typed client scaffold)
- Test: `apps/web/tests/a11y.spec.ts`

**Interfaces:**
- Produces: Fynryx tokens — ink canvas `#0B0C0E`, warm text `#F4F1EA`, verified accent `#3FA37A`, suspected amber `#C9913D`, defect red `#C4473A`; editorial sans + monospace for evidence; WCAG 2.2 AA.
- Produces: a typed API client generated from `packages/contracts/typescript`, with fixture adapters for screens. It is regenerated from the B3 OpenAPI document once that lands; component signatures do not change.

- [ ] **Step 1: Failing a11y test**

```ts
import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
test("app shell has no serious a11y violations", async ({ page }) => {
  await page.goto("/runs");
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations.filter(v => v.impact === "serious")).toEqual([]);
});
```

- [ ] **Step 2: Run and verify failure**

Run: `pnpm -C apps/web exec playwright test tests/a11y.spec.ts`
Expected: FAIL.

- [ ] **Step 3: Implement tokens and shell**

```css
/* apps/web/app/globals.css */
:root {
  --canvas: #0B0C0E;
  --text: #F4F1EA;
  --verified: #3FA37A;
  --suspected: #C9913D;
  --defect: #C4473A;
  --muted: #8B8E94;
  --font-sans: "Söhne", "Inter", system-ui, sans-serif;
  --font-mono: "Berkeley Mono", "JetBrains Mono", monospace;
}
body { background: var(--canvas); color: var(--text); font-family: var(--font-sans); }
.mono { font-family: var(--font-mono); }
:focus-visible { outline: 2px solid var(--verified); outline-offset: 2px; }
```

No gradients. No decorative cards. List/detail layout with a persistent left rail.

- [ ] **Step 4: Run test**

Run: `pnpm -C apps/web exec playwright test tests/a11y.spec.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web && git commit -m "feat(web): add Fynryx design tokens and accessible app shell"
```

---

### Task H2: Runs list, run creation, and live run states

**Owner:** WS-H
**Unblocked by:** contract freeze for fixture-backed screens; final API integration after B3.
**Files:**
- Create: `apps/web/app/runs/page.tsx`, `apps/web/app/runs/new/page.tsx`, `apps/web/app/runs/[id]/page.tsx`
- Create: `apps/web/components/run-state.tsx`
- Test: `apps/web/tests/runs.spec.ts`

**Interfaces:**
- Consumes: generated OpenAPI client.
- Produces: create-run form with authorized-target validation; all ten run states rendered distinctly; polling refresh; cancel action.

- [ ] **Step 1: Failing tests**

```ts
test("run creation rejects unauthorized target", async ({ page }) => {
  await page.goto("/runs/new");
  await page.getByLabel("Target URL").fill("https://evil.example");
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page.getByText("Target is not authorized")).toBeVisible();
});

test("cancelled run shows termination reason and preserved results", async ({ page }) => {
  await page.goto("/runs/cancelled-run");
  await expect(page.getByText("Cancelled")).toBeVisible();
  await expect(page.getByText("Partial results preserved")).toBeVisible();
  await expect(page.getByText("Completed audit")).toHaveCount(0);
});
```

- [ ] **Step 2: Run and verify failure**

Run: `pnpm -C apps/web exec playwright test tests/runs.spec.ts`
Expected: FAIL.

- [ ] **Step 3: Implement state component**

```tsx
const STATES = {
  QUEUED: { label: "Queued", tone: "muted" },
  RUNNING: { label: "Running", tone: "active" },
  VERIFYING: { label: "Verifying", tone: "active" },
  FINALIZING: { label: "Finalizing", tone: "active" },
  COMPLETED: { label: "Completed", tone: "verified" },
  CANCELLED: { label: "Cancelled", tone: "suspected" },
  TIMED_OUT: { label: "Timed out", tone: "suspected" },
  BUDGET_EXCEEDED: { label: "Budget exceeded", tone: "suspected" },
  FAILED: { label: "Failed", tone: "defect" },
} as const;
export function RunState({ state }: { state: keyof typeof STATES }) {
  const s = STATES[state];
  return <span role="status" aria-live="polite" data-tone={s.tone}>{s.label}</span>;
}
```

Partial runs render "Partial results preserved" and the termination reason; never the completed-audit layout.

- [ ] **Step 4: Run tests**

Run: `pnpm -C apps/web exec playwright test tests/runs.spec.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web && git commit -m "feat(web): add runs list, creation, and run state views"
```

---

### Task H3: Finding detail, evidence viewer, and evidence states

**Owner:** WS-H
**Unblocked by:** contract freeze for fixture-backed screens; final API integration after B3.
**Files:**
- Create: `apps/web/app/runs/[id]/findings/[findingId]/page.tsx`
- Create: `apps/web/components/evidence/{screenshot,trace,attempts,states}.tsx`
- Test: `apps/web/tests/finding.spec.ts`

**Interfaces:**
- Produces: verification-first hierarchy; suspected vs verified visual distinction; expired/withheld/loading-failure evidence states.

- [ ] **Step 1: Failing tests**

```ts
test("suspected finding is visually distinct from verified", async ({ page }) => {
  await page.goto("/runs/r1/findings/unverified-1");
  await expect(page.getByText("Suspected — not independently verified")).toBeVisible();
});

test("withheld evidence shows explicit notice", async ({ page }) => {
  await page.goto("/runs/r1/findings/withheld-1");
  await expect(page.getByText("Evidence withheld by redaction policy")).toBeVisible();
  await expect(page.getByText("Fully confirmed")).toHaveCount(0);
});

test("expired evidence offers refresh", async ({ page }) => {
  await page.goto("/runs/r1/findings/expired-1");
  await expect(page.getByRole("button", { name: "Refresh evidence" })).toBeVisible();
});

test("artifact loading failure shows retry not blank", async ({ page }) => {
  await page.goto("/runs/r1/findings/loadfail-1");
  await expect(page.getByText("Evidence failed to load")).toBeVisible();
});
```

- [ ] **Step 2: Run and verify failure**

Run: `pnpm -C apps/web exec playwright test tests/finding.spec.ts`
Expected: FAIL.

- [ ] **Step 3: Implement evidence states**

```tsx
export function Evidence({ artifact }: { artifact: Artifact }) {
  if (artifact.redaction_status === "WITHHELD") {
    return <Notice tone="suspected">Evidence withheld by redaction policy</Notice>;
  }
  if (artifact.load_state === "error") {
    return <Notice tone="defect" action={<button onClick={retry}>Retry</button>}>Evidence failed to load</Notice>;
  }
  if (artifact.url_state === "expired") {
    return <Notice action={<button onClick={refresh}>Refresh evidence</button>}>Evidence link expired</Notice>;
  }
  return <EvidenceBody artifact={artifact} />;
}
```

Header shows `verification_status`, `evidence_completeness`, and `release_eligible` as separate rows. "Fully confirmed" appears only when `release_eligible` is true.

- [ ] **Step 4: Run tests**

Run: `pnpm -C apps/web exec playwright test tests/finding.spec.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web && git commit -m "feat(web): add finding detail with evidence states"
```

---

### Task H4: Frontend browser verification and responsive checks

**Owner:** WS-H
**Files:**
- Create: `apps/web/tests/responsive.spec.ts`, `apps/web/tests/keyboard.spec.ts`
- Modify: `apps/web/playwright.config.ts`

**Interfaces:**
- Produces: Playwright projects for desktop (1440×900) and tablet (768×1024); keyboard-only run creation; no horizontal scroll of evidence.

- [ ] **Step 1: Failing tests**

```ts
for (const viewport of [{ width: 1440, height: 900 }, { width: 768, height: 1024 }]) {
  test(`finding page usable at ${viewport.width}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto("/runs/r1/findings/f1");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(overflow).toBe(false);
  });
}

test("run creation is keyboard operable", async ({ page }) => {
  await page.goto("/runs/new");
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Target URL")).toBeFocused();
});
```

- [ ] **Step 2: Run and verify failure**

Run: `pnpm -C apps/web exec playwright test tests/responsive.spec.ts tests/keyboard.spec.ts`
Expected: FAIL.

- [ ] **Step 3: Fix layout and focus order**

Ensure the evidence viewer switches to tabs below 768px, the left rail collapses, and focus order follows DOM order. Add `overflow-x: hidden` only after confirming no content is clipped.

- [ ] **Step 4: Run tests**

Run: `pnpm -C apps/web exec playwright test`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web && git commit -m "test(web): verify responsive layout and keyboard access"
```

---

## Milestone M8 — Operations, qualification, and demo (WS-I)

### Task I1: Health checks, logging, migrations, backup, retention, and limits

**Owner:** WS-I
**Files:**
- Create: `services/api/routes/health.py`, `services/orchestrator/health.py`, `services/agent/health.py`
- Create: `infrastructure/backup/backup.sh`, `infrastructure/backup/restore.sh`
- Create: `services/orchestrator/cleanup.py`
- Test: `tests/ops/test_health.py`, `tests/ops/test_retention.py`

**Interfaces:**
- Produces: `/health` (liveness) and `/ready` (DB/Redis/MinIO checks); structured JSON logs with `run_id`, `attempt_id`, `agent_id`; artifact cleanup at 30 days; run cleanup at 90 days; benchmark cleanup at 180 days; orphan upload cleanup.

- [ ] **Step 1: Failing tests**

```python
def test_ready_fails_when_redis_down(client, stop_redis):
    assert client.get("/ready").status_code == 503

def test_artifact_expiry_after_30_days(db, artifact_factory):
    a = artifact_factory(created_at=days_ago(31))
    run_cleanup(db)
    assert db.scalar("select count(*) from artifacts where id=:i", {"i": a.id}) == 0

def test_historical_benchmark_survives_artifact_expiry(db, benchmark_result):
    expire_artifacts(db)
    assert benchmark_result.reload().metrics["discovery_rate"] is not None
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest tests/ops -v`
Expected: FAIL.

- [ ] **Step 3: Implement cleanup and health**

```python
def run_cleanup(db):
    db.execute(text("delete from artifacts where expires_at < now()"))
    db.execute(text("delete from runs where finished_at < now() - interval '90 days'"))
    db.execute(text("delete from benchmark_runs where created_at < now() - interval '180 days'"))
    db.execute(text("delete from artifacts a where not exists (select 1 from finding_evidence e where e.artifact_id=a.id) and a.created_at < now() - interval '1 day'"))
```

Retention deletion never mutates stored benchmark metrics or adjudication records before their 180-day expiry.

- [ ] **Step 4: Run tests**

Run: `pytest tests/ops -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services infrastructure tests/ops && git commit -m "feat(ops): add health, logging, retention, and backup"
```

---

### Task I2: Deployment and private access

**Owner:** WS-I
**Files:**
- Create: `docker-compose.yml`, `infrastructure/Caddyfile`, `.env.example`, `README.md`
- Test: `tests/deploy/test_compose_config.py`

**Interfaces:**
- Produces: full stack; `sentinel.fynryx.com` via Caddy with TLS; invite-only; no anonymous run creation; private MinIO; daily spend limit $20; max concurrent runs 2.

- [ ] **Step 1: Failing config test**

```python
def test_compose_defines_required_services():
    import yaml
    cfg = yaml.safe_load(open("docker-compose.yml"))
    assert {"web", "api", "orchestrator", "agent", "browser", "proxy", "postgres", "redis", "minio", "demo-booking"} <= set(cfg["services"])

def test_no_anonymous_run_creation():
    cfg = open("infrastructure/Caddyfile").read()
    assert "basicauth" in cfg or "forward_auth" in cfg
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest tests/deploy -v`
Expected: FAIL.

- [ ] **Step 3: Implement deployment**

```caddyfile
sentinel.fynryx.com {
  encode zstd gzip
  forward_auth api:8000 {
    uri /auth/verify
    copy_headers X-User-Id
  }
  reverse_proxy web:3000
  reverse_proxy /api/* api:8000
}
```

`.env.example` documents every variable, including `MODEL_EXPLORE`, `MODEL_FUNCTIONAL`, `MODEL_VERIFY`, provider base URL/key, budgets, retention, and verifier token. No secret has a default value.

- [ ] **Step 4: Run tests and boot the stack**

Run: `pytest tests/deploy -v && docker compose up -d --build && curl -f http://localhost:8000/ready`
Expected: PASS and `200`.

- [ ] **Step 5: Commit**

```bash
git add docker-compose.yml infrastructure .env.example README.md tests/deploy
git commit -m "feat(deploy): add compose stack and private access"
```

---

### Task I3: Integrated security and reliability validation

**Owner:** WS-I (independent validation)
**Files:**
- Create: `tests/acceptance/test_gates.py`
- Create: `tests/acceptance/test_integration_boundaries.py`
- Modify: `.github/workflows/ci.yml`

**Interfaces:**
- Produces: CI jobs `security-suite`, `reliability-suite`, `contract-drift`, `web-e2e`; a release gate script that fails if any mandatory suite fails.
- **Owning tests live in their workstreams:** WS-C writes duplicate-delivery/stale-write/cancellation/budget tests; WS-D writes redaction and policy-gate tests; WS-E writes SSRF and browser-boundary tests; WS-F writes verification-determinism tests; WS-G writes qualification tests. WS-I validates the assembled system and never substitutes for those tests.

- [ ] **Step 1: Write the failing gate test**

```python
REQUIRED = [
    "tests/security/test_ssrf_boundary.py",
    "tests/security/test_browser_boundary.py",
    "tests/security/test_prompt_injection.py",
    "tests/security/test_destructive_actions.py",
    "tests/security/test_evidence_leakage.py",
    "tests/reliability/test_duplicate_delivery.py",
    "tests/reliability/test_stale_writes.py",
    "tests/reliability/test_cancellation.py",
    "tests/reliability/test_budget_exhaustion.py",
    "tests/reliability/test_report_idempotency.py",
    "tests/reliability/test_verification_determinism.py",
]

def test_all_mandatory_suites_exist():
    from pathlib import Path
    for rel in REQUIRED:
        assert Path(rel).is_file(), rel
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest tests/acceptance/test_gates.py -v`
Expected: FAIL — files missing.

- [ ] **Step 3: Add integrated cross-service checks (owning tests already exist)**

`tests/acceptance/test_integration_boundaries.py` asserts assembled-system behavior:

```python
def test_agent_worker_never_receives_provider_key_in_browser_env(compose):
    assert "PROVIDER_API_KEY" not in compose.exec("browser", "env")

def test_cancel_propagates_from_api_to_worker_and_persists_partial(compose, run):
    compose.exec("api", f"curl -XPOST localhost:8000/runs/{run.id}/cancel")
    assert run.wait_for_state("CANCELLED")
    assert run.findings_preserved() > 0

def test_daily_limit_enforced_across_two_concurrent_runs(compose):
    with compose.start_two_runs() as (a, b):
        assert a.cost + b.cost <= 20.00

def test_withheld_artifact_not_served_through_api(compose, withheld):
    assert compose.get(f"/artifacts/{withheld.id}/url").status_code == 410
```

The owning suites (`tests/security/test_prompt_injection.py`, `test_destructive_actions.py`,
`test_evidence_leakage.py`, `tests/reliability/test_duplicate_delivery.py`,
`test_stale_writes.py`, `test_cancellation.py`, `test_budget_exhaustion.py`,
`test_report_idempotency.py`, `test_verification_determinism.py`) are authored and committed in
Tasks C1–C4, D2–D4, E2–E3, F1–F2, and G3, and run here as integration gates.

- [ ] **Step 4: Run the full gate**

Run: `pytest tests/security tests/reliability tests/acceptance -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests .github/workflows/ci.yml && git commit -m "test: add security and reliability acceptance gates"
```

---

### Task I4: Live benchmark qualification and demo readiness

**Owner:** WS-I
**Files:**
- Create: `benchmarks/qualify_live.py`, `docs/demo/recording-checklist.md`
- Create: `docs/demo/application-assets.md`

**Interfaces:**
- Produces: predetermined 3-run batch per environment (defective and clean); preserved results; median/variability report; demo checklist that forbids hardcoded findings or fabricated metrics.

- [ ] **Step 1: Write the failing qualification test (fixture-backed)**

```python
def test_live_batch_is_predetermined_and_complete(fake_live_batch):
    result = qualify_live(fake_live_batch)
    assert result.batch_id == fake_live_batch.batch_id
    assert len(result.runs) == 6  # 3 per environment
    assert result.preserved_attempts == 6
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest benchmarks/tests/test_qualify_live.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement and document**

`qualify_live.py` records the batch configuration before execution, runs 3 live runs per environment with identical model configuration and budgets, preserves every attempt, and emits individual results, medians, and variability. `recording-checklist.md` requires: create run, live agent activity, candidate finding, verification replay, evidence viewer, export; no hardcoded findings; no edited timing that misrepresents execution.

- [ ] **Step 4: Run tests**

Run: `pytest benchmarks/tests/test_qualify_live.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add benchmarks docs/demo && git commit -m "feat(benchmark): add live qualification and demo checklist"
```

---

## 2. Dependency ordering and parallel workstreams

Nine milestones: M0, M1, M2, M3, M4, M5, M6, M7, M8.

```
M0: A1 → A2 (contract freeze, tag contracts-v1) → A3
                │
    ┌───────────┼──────────────┬─────────────┬──────────────┐
    ▼           ▼              ▼             ▼              ▼
M1: C1→C2→C3→C4   M2: B1→B2→B3   M3: D0→D1→D2→D3→D4→D5   M6: G1→G2→G3
                                   │
                                   ▼
M4:                          E1→E2→E3
                                   │
                                   ▼
M5:                          F1→F2
                                   │
M7: H1→H2→H3→H4  (H1 after A2; H2/H3 fixture-backed after A2, final integration after B3)
                                   │
M8: I1→I2→I3→I4 (last; independent integrated validation)
```

Parallel start after contract freeze: WS-B, WS-C, WS-D (D0 freezes the browser interface), WS-G,
and WS-H foundations. WS-E implements `PlaywrightEngine` against the D0 interface and begins
after D3 publishes the tool contract. WS-F begins after E1 publishes the trace contract. WS-H
final backend integration begins after B3 publishes OpenAPI. WS-I after all, validating rather
than authoring the owning security/reliability suites.

---

## 3. Git and integration strategy

- `main` protected; no direct pushes after M0.
- Branch per task group: `feat/a-contracts`, `feat/c-reliability`, `feat/b-api`, `feat/d-agent`, `feat/e-browser`, `feat/f-verifier`, `feat/g-benchmark`, `feat/h-web`, `feat/i-ops`.
- Conventional commits; one logical change per commit; tests committed with code.
- PR requires: CI green, contract-drift check, one independent review, no unresolved P0/P1 review findings.
- Squash-merge; delete branch.
- Milestone tags after integration: `mvp-m0` … `mvp-m8`.
- Contract changes after `contracts-v1` require an ADR and version bump; CI fails otherwise.

---

## 4. Test-driven implementation requirements

- Every behavior change starts with a failing test; run it and confirm the failure message before implementing.
- No implementation code is committed without a corresponding test that fails without it.
- Use the fake provider for all deterministic tests; live provider calls only in the separate live benchmark job.
- Recorded-provider fixtures are never presented as evidence of autonomous discovery.
- Security tests are mandatory, not optional, and run on every PR.
- A task is complete only when its tests pass, the full suite passes, and an independent review approves.

---

## 5. Acceptance gates

| Gate | Requirement | Blocking |
|---|---|---|
| G1 Contracts | `contracts-v1` frozen; drift check green | yes |
| G2 Security | SSRF, browser boundary, prompt injection, destructive actions, evidence leakage suites green | yes |
| G3 Reliability | duplicate delivery, stale writes, cancellation, budget, report idempotency, verification determinism green | yes |
| G4 Benchmark | 3 live runs per environment, all attempts preserved, adjudication complete, thresholds met | yes |
| G5 Frontend | a11y, responsive, keyboard, evidence-state browser tests green | yes |
| G6 Deployment | compose boots, `/ready` 200, private access enforced | yes |
| G7 Demo | genuine 2–3 minute recording, no fabricated results | yes |

---

## 6. Self-review notes

- **Counts:** nine milestones (M0–M8), nine workstreams, 31 tasks (D0–D5 included).
- Spec coverage: architecture (tasks A–I), contracts (A2), reliability (C1–C4), security (D0, D2, D3, E2, E3), verification (F1–F2), demo/benchmark (G1–G3), frontend (H1–H4), ops (I1–I4).
- **Metric populations:** adjudication and false-positive metrics include every confirmed finding regardless of `release_eligible`; reproduction, evidence completeness, and release eligibility are reported separately (Task G2).
- **Freeze points:** evidence completeness freezes at execution finalization (Task F2); qualification results freeze only after adjudication is complete (Task G3).
- **Unblocking:** D0 freezes `BrowserEngine` with a deterministic double; WS-H foundations start after contract freeze with fixture-backed screens.
- **Owning tests:** security and reliability tests are authored in their workstreams; WS-I performs integrated validation (Task I3).
- **Execution independence:** ownership, contract governance, ordering, and independent review apply to inline and subagent execution alike; no unverified subagent use is claimed.
- Type consistency: `RunState`, `VerificationStatus`, `EvidenceCompleteness`, `AdjudicationOutcome`, and `AttemptOutcome` names are used identically across tasks.
- No placeholders: each task names exact files, interfaces, and test/implementation code. The frontend tasks specify the behavior and representative code; the implementer must still write the remaining components, but the acceptance tests define the contract.
