"""Persist and list versioned comparisons linked to run reports."""

import json

from sentinel_runtime.comparisons import validate_comparison
from sqlalchemy import text


class ComparisonError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _iso(value):
    return value.isoformat() if value is not None else None


def serialize_comparison(row) -> dict:
    return {
        "id": str(row.id),
        "run_id": str(row.run_id),
        "original_report_id": str(row.original_report_id) if row.original_report_id else None,
        "parent_comparison_id": (
            str(row.parent_comparison_id) if row.parent_comparison_id else None
        ),
        "version": row.version,
        "decision": row.decision,
        "payload": row.payload,
        "created_at": _iso(row.created_at),
    }


def create_comparison(db, run_id: str, payload: dict, parent_comparison_id=None) -> dict:
    run = db.execute(
        text("select id from runs where id=cast(:id as uuid)"), {"id": run_id}
    ).first()
    if run is None:
        raise ComparisonError("run not found", 404)
    validation = validate_comparison(payload)
    if validation["problems"]:
        raise ComparisonError("; ".join(validation["problems"]), 422)
    if parent_comparison_id:
        parent = db.execute(
            text("select id from comparisons where id=cast(:id as uuid)"),
            {"id": parent_comparison_id},
        ).first()
        if parent is None:
            raise ComparisonError("parent comparison not found", 422)
    report = db.execute(
        text(
            """select id from run_reports
               where run_id=cast(:id as uuid)
               order by version desc limit 1"""
        ),
        {"id": run_id},
    ).first()
    version = (
        db.execute(
            text(
                """select coalesce(max(version), 0) + 1 from comparisons
                   where run_id=cast(:id as uuid)"""
            ),
            {"id": run_id},
        ).scalar()
        or 1
    )
    stored_payload = dict(payload)
    stored_payload["decision"] = validation["decision"]
    row = db.execute(
        text(
            """insert into comparisons
               (id, run_id, original_report_id, parent_comparison_id, version,
                decision, payload)
               values (gen_random_uuid(), cast(:run as uuid), :report,
                       cast(:parent as uuid), :version, :decision, cast(:payload as jsonb))
               returning id, run_id, original_report_id, parent_comparison_id,
                         version, decision, payload, created_at"""
        ),
        {
            "run": run_id,
            "report": report.id if report else None,
            "parent": parent_comparison_id,
            "version": version,
            "decision": validation["decision"],
            "payload": json.dumps(stored_payload),
        },
    ).first()
    return serialize_comparison(row)


def list_comparisons(db, run_id: str) -> list[dict]:
    rows = db.execute(
        text(
            """select id, run_id, original_report_id, parent_comparison_id,
                      version, decision, payload, created_at
               from comparisons where run_id=cast(:id as uuid)
               order by version"""
        ),
        {"id": run_id},
    ).fetchall()
    return [serialize_comparison(row) for row in rows]
