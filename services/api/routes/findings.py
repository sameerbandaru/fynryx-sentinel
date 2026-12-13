from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from db.session import SessionLocal

router = APIRouter()

_COLUMNS = """id, run_id, category, title, severity, confidence,
              verification_status, evidence_completeness, release_eligible,
              expected, actual, routes, elements, failure_signature"""


def serialize(row):
    return {
        "id": str(row.id),
        "run_id": str(row.run_id),
        "category": row.category,
        "title": row.title,
        "severity": row.severity,
        "confidence": row.confidence,
        "verification_status": row.verification_status,
        "evidence_completeness": row.evidence_completeness,
        "release_eligible": row.release_eligible,
        "expected": row.expected,
        "actual": row.actual,
        "routes": row.routes,
        "elements": row.elements,
        "failure_signature": row.failure_signature,
    }


@router.get("/runs/{run_id}/findings")
def list_findings(run_id: str):
    with SessionLocal() as db:
        rows = db.execute(
            text(
                f"""select {_COLUMNS} from findings
                    where run_id = cast(:id as uuid)
                    order by release_eligible desc, verification_status, id"""
            ),
            {"id": run_id},
        ).fetchall()
    return [serialize(r) for r in rows]


@router.get("/findings/{finding_id}")
def get_finding(finding_id: str):
    with SessionLocal() as db:
        row = db.execute(
            text(f"select {_COLUMNS} from findings where id = cast(:id as uuid)"),
            {"id": finding_id},
        ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="finding not found")
    return serialize(row)
