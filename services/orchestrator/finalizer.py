"""Report finalizer: idempotent snapshot for terminal runs."""

import json

from fynryx_contracts import RunState
from reports import generate_report
from sentinel_runtime.comparisons import validate_comparison
from sqlalchemy import text
from state_machine import TERMINAL


def _iso(value):
    return value.isoformat() if value is not None else None


def _finding_snapshot(db, finding):
    attempts = db.execute(
        text(
            """select attempt_no, outcome, assertion_results, finished_at
               from verification_attempts
               where finding_id=:id
               order by attempt_no"""
        ),
        {"id": finding.id},
    ).fetchall()
    evidence = db.execute(
        text(
            """select e.role, a.id as artifact_id, a.kind, a.redaction_status,
                      a.sha256, a.size, a.policy_version
               from finding_evidence e
               join artifacts a on a.id = e.artifact_id
               where e.finding_id=:id
               order by e.role"""
        ),
        {"id": finding.id},
    ).fetchall()
    return {
        "id": str(finding.id),
        "category": finding.category,
        "title": finding.title,
        "severity": finding.severity,
        "confidence": finding.confidence,
        "verification_status": finding.verification_status,
        "evidence_completeness": finding.evidence_completeness,
        "release_eligible": finding.release_eligible,
        "expectation_status": finding.expectation_status,
        "expectation_source": finding.expectation_source,
        "verification_reason": finding.verification_reason,
        "assertion": finding.assertion,
        "expected": finding.expected,
        "actual": finding.actual,
        "routes": finding.routes or [],
        "elements": finding.elements or [],
        "failure_signature": finding.failure_signature,
        "verification_attempts": [
            {
                "attempt_no": attempt.attempt_no,
                "outcome": attempt.outcome,
                "assertion_results": attempt.assertion_results,
                "finished_at": _iso(attempt.finished_at),
            }
            for attempt in attempts
        ],
        "evidence": [
            {
                "role": item.role,
                "artifact_id": str(item.artifact_id),
                "kind": item.kind,
                "redaction_status": item.redaction_status,
                "sha256": item.sha256,
                "size": item.size,
                "policy_version": item.policy_version,
            }
            for item in evidence
        ],
    }


def finalize_run(db, run_id, version=1, comparison=None, parent_comparison_id=None):
    row = db.execute(
        text(
            """select id, state, termination_reason, target_url, objective,
                      policy_snapshot->>'mode' as mode,
                      created_at, started_at, finished_at,
                      budget_limit_units, budget_spent_units
               from runs where id=:id"""
        ),
        {"id": run_id},
    ).first()
    if row is None or RunState(row.state) not in TERMINAL:
        return None
    findings = db.execute(
        text(
            """select id, category, title, severity, confidence,
                      verification_status, evidence_completeness, release_eligible,
                      expectation_status, expectation_source, verification_reason,
                      assertion, expected, actual, routes, elements, failure_signature
               from findings where run_id=:id
               order by release_eligible desc, verification_status, id"""
        ),
        {"id": run_id},
    ).fetchall()
    executions = db.execute(
        text(
            """select role, state, usage from agent_executions
               where run_id=:id order by role"""
        ),
        {"id": run_id},
    ).fetchall()
    snapshot = {
        "run_id": str(row.id),
        "state": row.state,
        "termination_reason": row.termination_reason,
        "partial": row.state != "COMPLETED",
        "target_url": row.target_url,
        "objective": row.objective,
        "mode": row.mode,
        "created_at": _iso(row.created_at),
        "started_at": _iso(row.started_at),
        "finished_at": _iso(row.finished_at),
        "budget": {
            "limit_units": row.budget_limit_units,
            "spent_units": row.budget_spent_units,
        },
        "executions": [
            {"role": execution.role, "state": execution.state, "usage": execution.usage or {}}
            for execution in executions
        ],
        "findings": [_finding_snapshot(db, finding) for finding in findings],
    }
    report = generate_report(db, run_id, version, snapshot)
    if comparison is not None:
        validation = validate_comparison(comparison)
        if validation["problems"]:
            raise ValueError("; ".join(validation["problems"]))
        report_row = db.execute(
            text(
                """select id from run_reports
                   where run_id=:r and version=:v"""
            ),
            {"r": run_id, "v": version},
        ).first()
        next_version = (
            db.execute(
                text(
                    """select coalesce(max(version), 0) + 1 from comparisons
                       where run_id=:r"""
                ),
                {"r": run_id},
            ).scalar()
            or 1
        )
        payload = dict(comparison)
        payload["decision"] = validation["decision"]
        db.execute(
            text(
                """insert into comparisons
                   (id, run_id, original_report_id, parent_comparison_id, version,
                    decision, payload)
                   values (gen_random_uuid(), :r, :rep, cast(:parent as uuid),
                           :v, :d, cast(:p as jsonb))"""
            ),
            {
                "r": run_id,
                "rep": report_row.id if report_row else None,
                "parent": parent_comparison_id,
                "v": next_version,
                "d": validation["decision"],
                "p": json.dumps(payload),
            },
        )
    return report
