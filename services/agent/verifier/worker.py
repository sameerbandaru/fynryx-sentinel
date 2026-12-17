"""Independent verification worker.

Replays each candidate trace twice in fresh contexts, evaluates observable
assertions deterministically, and persists both attempts. No LLM judgment.
"""

import json
import os
from types import SimpleNamespace

from fynryx_contracts import RunPolicySnapshot
from runtime.fencing import lease_for_job
from runtime.journeys import assert_lease
from sentinel_runtime.leases import heartbeat
from sqlalchemy import text

from verifier.assertions import evaluate
from verifier.evidence import (
    compute_release_eligible,
    freeze_evidence_completeness,
)
from verifier.matrix import AttemptOutcome, classify


class _PageAdapter:
    """Adapts a PlaywrightContext observation to the assertion evaluator."""

    def __init__(self, ctx):
        self._ctx = ctx

    def text(self, selector):
        state = self._ctx.observe()
        return state.text(selector)

    def has_element(self, name):
        state = self._ctx.observe()
        return name.lstrip("#") in state.dom


def _load_trace(db, finding_id, store):
    row = db.execute(
        text(
            """select a.storage_key from finding_evidence e
               join artifacts a on a.id=e.artifact_id
               where e.finding_id=:f and e.role='trace'"""
        ),
        {"f": finding_id},
    ).first()
    if row is None:
        return None
    data = store.get(row.storage_key)
    return json.loads(data.decode())


def _replay_once(engine, policy, trace, assertion, seed=1):
    ctx = engine.open_context(policy)
    try:
        ctx.reset_state(seed)
        for step in trace:
            from fynryx_contracts import AgentAction

            action = AgentAction(
                tool=step["tool"],
                params=step.get("params") or {},
                assertion=step.get("assertion"),
            )
            result = ctx.act(action)
            if not result.ok:
                return AttemptOutcome.EXECUTION_FAILED
        # Candidate assertions describe expected behavior; the defect is reproduced
        # when replay fails the assertion again.
        reproduced = not evaluate(assertion, _PageAdapter(ctx))
        return AttemptOutcome.REPRODUCED if reproduced else AttemptOutcome.NOT_REPRODUCED
    except Exception:
        return AttemptOutcome.EXECUTION_FAILED
    finally:
        ctx.close()


def verify_finding(db, lease, finding_id, engine, policy, store, seed=1):
    assert_lease(db, lease)
    finding = db.execute(
        text(
            """select id, run_id, assertion from findings where id=:id"""
        ),
        {"id": finding_id},
    ).first()
    if finding is None:
        raise ValueError(f"finding {finding_id} not found")

    trace = _load_trace(db, finding_id, store)
    if trace is None or not finding.assertion:
        outcome = AttemptOutcome.EXECUTION_FAILED
        attempts = [outcome, outcome]
    else:
        from fynryx_contracts import ObservableAssertion

        assertion = ObservableAssertion(**finding.assertion)
        attempts = [
            _replay_once(engine, policy, trace, assertion, seed),
            _replay_once(engine, policy, trace, assertion, seed),
        ]

    status = classify(attempts[0], attempts[1])
    for index, outcome in enumerate(attempts, start=1):
        db.execute(
            text(
                """insert into verification_attempts
                   (id, finding_id, attempt_no, outcome, assertion_results, finished_at)
                   values (gen_random_uuid(), :f, :n, :o, '{}'::jsonb, now())
                   on conflict (finding_id, attempt_no) do nothing"""
            ),
            {"f": finding_id, "n": index, "o": outcome.value},
        )

    evidence = _evidence(db, finding_id, attempts)
    subject = SimpleNamespace(
        evidence=evidence,
        verification_status=status,
        evidence_completeness=None,
    )
    completeness = freeze_evidence_completeness(subject)
    eligible = compute_release_eligible(subject)

    db.execute(
        text(
            """update findings
               set verification_status=:s, evidence_completeness=:e, release_eligible=:r
               where id=:id"""
        ),
        {"s": status.value, "e": completeness.value, "r": eligible, "id": finding_id},
    )
    return status


def _evidence(db, finding_id, attempts):
    rows = db.execute(
        text(
            """select e.role, a.redaction_status from finding_evidence e
               join artifacts a on a.id=e.artifact_id
               where e.finding_id=:f"""
        ),
        {"f": finding_id},
    ).fetchall()
    evidence = {
        row.role: SimpleNamespace(redaction_status=row.redaction_status) for row in rows
    }
    if all(a != AttemptOutcome.EXECUTION_FAILED for a in attempts):
        evidence.setdefault(
            "verification_attempts",
            SimpleNamespace(redaction_status="CLEAN"),
        )
    return evidence


def handle_verify_job(db, job, engine, store, seed=1):
    """Run a dispatched VERIFY job under the run's fenced lease."""
    lease = lease_for_job(db, job, os.environ.get("WORKER_ID", "agent-1"))
    heartbeat(db, lease)
    row = db.execute(
        text("select policy_snapshot from runs where id=:id"), {"id": job["run_id"]}
    ).first()
    policy = RunPolicySnapshot(**row.policy_snapshot)
    finding_id = (job.get("payload") or {}).get("finding_id")
    try:
        status = verify_finding(db, lease, finding_id, engine, policy, store, seed)
        db.commit()
        return status
    except Exception:
        db.rollback()
        raise
