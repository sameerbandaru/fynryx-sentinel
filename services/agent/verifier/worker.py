"""Independent verification worker.

Replays each candidate trace twice in fresh contexts, evaluates observable
assertions deterministically, validates the expectation against reviewed rules,
and persists inspectable attempt results. No LLM judgment.
"""

import hashlib
import json
import os
from datetime import UTC, datetime
from types import SimpleNamespace

from fynryx_contracts import (
    AgentAction,
    ObservableAssertion,
    RunPolicySnapshot,
    VerificationStatus,
)
from runtime.fencing import lease_for_job
from runtime.journeys import assert_lease
from security.policy_gate import TOOL_NAMES
from sentinel_runtime.leases import heartbeat
from sqlalchemy import text

from verifier.assertions import evaluate
from verifier.evidence import (
    compute_release_eligible,
    freeze_evidence_completeness,
)
from verifier.expectations import ExpectationCheck, validate_expectation
from verifier.matrix import AttemptOutcome, classify


class _PageAdapter:
    """Adapts a PlaywrightContext observation to the assertion evaluator."""

    def __init__(self, ctx):
        self._ctx = ctx

    def text(self, selector):
        state = self._ctx.observe()
        key = selector.lstrip("#")
        if key not in (state.dom or {}) and selector not in (state.dom or {}):
            return None
        return state.text(selector)

    def has_element(self, name):
        state = self._ctx.observe()
        key = name.lstrip("#")
        return key in (state.dom or {}) or name in (state.dom or {})

    def is_ready(self):
        state = self._ctx.observe()
        return bool(state.url and state.url != "about:blank" and (state.dom or {}))

    @property
    def url(self):
        return self._ctx.observe().url


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _load_trace(db, finding_id, store):
    row = db.execute(
        text(
            """select a.storage_key, a.redaction_status
               from finding_evidence e
               join artifacts a on a.id=e.artifact_id
               where e.finding_id=:f and e.role='trace'"""
        ),
        {"f": finding_id},
    ).first()
    if row is None:
        return None, "trace artifact not found"
    if row.redaction_status == "WITHHELD":
        return None, "trace artifact is withheld"
    try:
        data = store.get(row.storage_key)
        parsed = json.loads(data.decode())
    except Exception as exc:
        return None, f"trace artifact unreadable: {type(exc).__name__}: {exc}"
    return parsed, None


def _validate_trace(trace) -> str | None:
    if not isinstance(trace, list) or not trace:
        return "trace must be a non-empty list of action steps"
    for index, step in enumerate(trace):
        if not isinstance(step, dict):
            return f"trace step {index} is not an object"
        tool = step.get("tool")
        if tool not in TOOL_NAMES:
            return f"trace step {index} uses unsupported tool {tool!r}"
        if not isinstance(step.get("params") or {}, dict):
            return f"trace step {index} params must be an object"
        if "locator" in step and step.get("locator") is not None and not isinstance(
            step.get("locator"), dict
        ):
            return f"trace step {index} locator must be an object"
    return None


def _replay_once(engine, policy, trace, assertion, seed=1):
    record = {
        "outcome": AttemptOutcome.EXECUTION_FAILED.value,
        "assertion_result": None,
        "error": None,
        "reset": "ok",
        "steps": len(trace),
        "seed": seed,
        "started_at": _now(),
        "finished_at": None,
        "url": None,
    }
    ctx = engine.open_context(policy)
    try:
        reset_result = ctx.reset_state(seed)
        if reset_result is False:
            record["reset"] = "failed"
            record["error"] = "state reset failed"
            return record
        for step in trace:
            preconditions = step.get("preconditions") or {}
            expected_url = preconditions.get("url_pattern")
            if expected_url:
                current = ctx.observe().url
                if current != expected_url:
                    record["error"] = (
                        f"precondition failed: expected url {expected_url!r}, got {current!r}"
                    )
                    return record
            action = AgentAction(
                tool=step["tool"],
                params=step.get("params") or {},
                assertion=step.get("assertion"),
            )
            result = ctx.act(action)
            if not result.ok:
                record["error"] = f"action {step['tool']} failed: {result.error}"
                return record
        evaluation = evaluate(assertion, _PageAdapter(ctx))
        record["assertion_result"] = evaluation.as_dict()
        record["url"] = ctx.observe().url
        if evaluation.violated:
            record["outcome"] = AttemptOutcome.REPRODUCED.value
        elif evaluation.met:
            record["outcome"] = AttemptOutcome.NOT_REPRODUCED.value
        else:
            record["outcome"] = AttemptOutcome.EXECUTION_FAILED.value
            record["error"] = evaluation.reason or "assertion not evaluable"
        return record
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
        return record
    finally:
        record["finished_at"] = _now()
        ctx.close()


def _attempt_payload(record: dict, expectation: ExpectationCheck) -> dict:
    return {
        "expectation": expectation.as_dict(),
        "assertion": record.get("assertion_result"),
        "error": record.get("error"),
        "reset": record.get("reset"),
        "steps": record.get("steps"),
        "seed": record.get("seed"),
        "started_at": record.get("started_at"),
        "finished_at": record.get("finished_at"),
        "url": record.get("url"),
    }


def _existing_attempts(db, finding_id):
    rows = db.execute(
        text(
            """select attempt_no, outcome, assertion_results
               from verification_attempts
               where finding_id=:f order by attempt_no"""
        ),
        {"f": finding_id},
    ).fetchall()
    return rows


def _persist_attempt(db, finding_id, attempt_no, outcome, assertion_results):
    db.execute(
        text(
            """insert into verification_attempts
               (id, finding_id, attempt_no, outcome, assertion_results, finished_at)
               values (gen_random_uuid(), :f, :n, :o, cast(:r as jsonb), now())
               on conflict (finding_id, attempt_no) do nothing"""
        ),
        {
            "f": finding_id,
            "n": attempt_no,
            "o": outcome,
            "r": json.dumps(assertion_results),
        },
    )


def verify_finding(db, lease, finding_id, engine, policy, store, seed=1):
    assert_lease(db, lease)
    finding = db.execute(
        text(
            """select id, run_id, assertion, expectation_status,
                      expectation_source, verification_reason
               from findings where id=:id"""
        ),
        {"id": finding_id},
    ).first()
    if finding is None:
        raise ValueError(f"finding {finding_id} not found")

    existing = _existing_attempts(db, finding_id)
    if len(existing) >= 2:
        outcomes = [AttemptOutcome(row.outcome) for row in existing[:2]]
        status = classify(outcomes[0], outcomes[1])
        stored_expectation = (existing[0].assertion_results or {}).get("expectation") or {}
        expectation_status = stored_expectation.get(
            "status", getattr(finding, "expectation_status", "UNREVIEWED")
        )
        expectation_source = stored_expectation.get("rule") or getattr(
            finding, "expectation_source", None
        )
        reason = stored_expectation.get("reason") or getattr(
            finding, "verification_reason", None
        )
        if expectation_status == "REJECTED":
            status = VerificationStatus.INCONCLUSIVE
        evidence = _evidence(db, finding_id, outcomes, store)
        subject = SimpleNamespace(
            evidence=evidence,
            verification_status=status,
            evidence_completeness=None,
            expectation_status=expectation_status,
        )
        completeness = freeze_evidence_completeness(subject)
        eligible = compute_release_eligible(subject)
        db.execute(
            text(
                """update findings
                   set verification_status=:s, evidence_completeness=:e,
                       release_eligible=:r, expectation_status=:xs,
                       expectation_source=cast(:xsrc as jsonb),
                       verification_reason=:vr
                   where id=:id"""
            ),
            {
                "s": status.value,
                "e": completeness.value,
                "r": eligible,
                "xs": expectation_status,
                "xsrc": json.dumps(expectation_source) if expectation_source else None,
                "vr": reason,
                "id": finding_id,
            },
        )
        return status

    assertion = None
    expectation = ExpectationCheck("UNREVIEWED", "missing assertion")
    validation_error = None
    if finding.assertion:
        try:
            assertion = ObservableAssertion(**finding.assertion)
        except Exception as exc:
            validation_error = f"invalid assertion: {exc}"
            expectation = ExpectationCheck("REJECTED", validation_error)
    else:
        validation_error = "finding has no assertion"

    trace, trace_error = _load_trace(db, finding_id, store)
    trace_problem = trace_error or _validate_trace(trace)
    if not validation_error and not trace_problem:
        expectation = validate_expectation(assertion, policy, trace)
    elif trace_problem and not validation_error:
        expectation = ExpectationCheck("UNREVIEWED", trace_problem)
    if validation_error or trace_problem:
        error = validation_error or trace_problem
        record = {
            "outcome": AttemptOutcome.EXECUTION_FAILED.value,
            "assertion_result": None,
            "error": error,
            "reset": "not_run",
            "steps": 0,
            "seed": seed,
            "started_at": _now(),
            "finished_at": _now(),
            "url": None,
        }
        records = [dict(record), dict(record)]
    else:
        records = [
            _replay_once(engine, policy, trace, assertion, seed),
            _replay_once(engine, policy, trace, assertion, seed),
        ]

    outcomes = [AttemptOutcome(record["outcome"]) for record in records]
    status = classify(outcomes[0], outcomes[1])
    reason = None
    if expectation.status == "REJECTED":
        status = VerificationStatus.INCONCLUSIVE
        reason = expectation.reason
    elif records[0].get("error"):
        reason = records[0]["error"]
    elif expectation.status == "UNREVIEWED":
        reason = expectation.reason
    elif outcomes[0] == AttemptOutcome.NOT_REPRODUCED:
        reason = "expected behavior was observed; finding not reproduced"
    elif outcomes[0] == AttemptOutcome.EXECUTION_FAILED:
        reason = "verification execution failed"

    for index, record in enumerate(records, start=1):
        _persist_attempt(
            db,
            finding_id,
            index,
            record["outcome"],
            _attempt_payload(record, expectation),
        )

    evidence = _evidence(db, finding_id, outcomes, store)
    subject = SimpleNamespace(
        evidence=evidence,
        verification_status=status,
        evidence_completeness=None,
        expectation_status=expectation.status,
    )
    completeness = freeze_evidence_completeness(subject)
    eligible = compute_release_eligible(subject)

    expectation_source = expectation.rule
    if expectation_source is None:
        expectation_source = {
            "status": expectation.status,
            "reason": expectation.reason,
        }
    db.execute(
        text(
            """update findings
               set verification_status=:s, evidence_completeness=:e,
                   release_eligible=:r, expectation_status=:xs,
                   expectation_source=cast(:xsrc as jsonb),
                   verification_reason=:vr
               where id=:id"""
        ),
        {
            "s": status.value,
            "e": completeness.value,
            "r": eligible,
            "xs": expectation.status,
            "xsrc": json.dumps(expectation_source),
            "vr": reason,
            "id": finding_id,
        },
    )
    return status


def _evidence(db, finding_id, attempts, store):
    rows = db.execute(
        text(
            """select e.role, a.redaction_status, a.storage_key, a.sha256
               from finding_evidence e
               join artifacts a on a.id=e.artifact_id
               where e.finding_id=:f"""
        ),
        {"f": finding_id},
    ).fetchall()
    evidence = {}
    for row in rows:
        readable = True
        hash_valid = True
        try:
            data = store.get(row.storage_key)
            hash_valid = hashlib.sha256(data).hexdigest() == row.sha256
        except Exception:
            readable = False
            hash_valid = False
        evidence[row.role] = SimpleNamespace(
            redaction_status=row.redaction_status,
            readable=readable,
            hash_valid=hash_valid,
        )
    if all(a != AttemptOutcome.EXECUTION_FAILED for a in attempts):
        evidence.setdefault(
            "verification_attempts",
            SimpleNamespace(redaction_status="CLEAN", readable=True, hash_valid=True),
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
