"""Report finalizer: idempotent snapshot for terminal runs."""

from fynryx_contracts import RunState
from reports import generate_report
from sqlalchemy import text
from state_machine import TERMINAL


def finalize_run(db, run_id, version=1):
    row = db.execute(
        text(
            """select id, state, termination_reason from runs where id=:id"""
        ),
        {"id": run_id},
    ).first()
    if row is None or RunState(row.state) not in TERMINAL:
        return None
    findings = db.execute(
        text(
            """select id, verification_status, evidence_completeness, release_eligible
               from findings where run_id=:id"""
        ),
        {"id": run_id},
    ).fetchall()
    snapshot = {
        "run_id": str(row.id),
        "state": row.state,
        "termination_reason": row.termination_reason,
        "partial": row.state != "COMPLETED",
        "findings": [
            {
                "id": str(f.id),
                "verification_status": f.verification_status,
                "evidence_completeness": f.evidence_completeness,
                "release_eligible": f.release_eligible,
            }
            for f in findings
        ],
    }
    return generate_report(db, run_id, version, snapshot)
