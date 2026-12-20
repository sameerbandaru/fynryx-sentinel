import json

from artifacts.storage import MinioArtifactStore
from auth.governance import (
    GovernanceError,
    require_scope_access,
    scoped_project_id,
)
from db.session import SessionLocal
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from services.regression import artifact_bytes, artifact_digest, render_regression_test
from sqlalchemy import text

router = APIRouter()

_COLUMNS = """id, run_id, category, title, severity, confidence,
              verification_status, evidence_completeness, release_eligible,
              expected, actual, routes, elements, failure_signature, assertion,
              expectation_status, expectation_source, verification_reason"""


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
        "assertion": row.assertion,
        "expectation_status": row.expectation_status,
        "expectation_source": row.expectation_source,
        "verification_reason": row.verification_reason,
    }


@router.get("/runs/{run_id}/findings")
def list_findings(
    run_id: str,
    request: Request,
    verification_status: str | None = None,
):
    allowed = {"CONFIRMED", "INTERMITTENT", "UNVERIFIED", "INCONCLUSIVE"}
    if verification_status is not None and verification_status not in allowed:
        raise HTTPException(status_code=422, detail="invalid verification status")
    sql = f"""select {_COLUMNS} from findings
              where run_id = cast(:id as uuid)"""
    params = {"id": run_id}
    if verification_status is not None:
        sql += " and verification_status = :status"
        params["status"] = verification_status
    sql += " order by release_eligible desc, verification_status, id"
    with SessionLocal() as db:
        try:
            scope = scoped_project_id(db, request)
            if scope:
                run_row = db.execute(
                    text(
                        "select project_id from runs where id=cast(:id as uuid)"
                    ),
                    {"id": run_id},
                ).first()
                if run_row is None or str(run_row.project_id) != str(scope):
                    raise HTTPException(status_code=404, detail="run not found")
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        rows = db.execute(text(sql), params).fetchall()
    return [serialize(r) for r in rows]


@router.get("/findings/{finding_id}")
def get_finding(finding_id: str, request: Request):
    with SessionLocal() as db:
        row = db.execute(
            text(
                """select f.id, f.run_id, f.category, f.title, f.severity,
                           f.confidence, f.verification_status,
                           f.evidence_completeness, f.release_eligible, f.expected,
                           f.actual, f.routes, f.elements, f.failure_signature,
                           f.assertion, f.expectation_status, f.expectation_source,
                           f.verification_reason, r.project_id
                    from findings f join runs r on r.id=f.run_id
                    where f.id = cast(:id as uuid)"""
            ),
            {"id": finding_id},
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="finding not found")
        try:
            require_scope_access(db, request, row.project_id)
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        evidence = db.execute(
            text(
                """select e.role, a.id as artifact_id, a.kind, a.content_type,
                          a.redaction_status, a.expires_at, a.sha256, a.size,
                          a.policy_version
                   from finding_evidence e
                   join artifacts a on a.id = e.artifact_id
                   where e.finding_id = cast(:id as uuid)
                   order by e.role"""
            ),
            {"id": finding_id},
        ).fetchall()
        attempts = db.execute(
            text(
                """select attempt_no, outcome, assertion_results, finished_at
                   from verification_attempts
                   where finding_id = cast(:id as uuid)
                   order by attempt_no"""
            ),
            {"id": finding_id},
        ).fetchall()
    body = serialize(row)
    body["evidence"] = [
        {
            "role": item.role,
            "artifact_id": str(item.artifact_id),
            "kind": item.kind,
            "content_type": item.content_type,
            "redaction_status": item.redaction_status,
            "expires_at": item.expires_at.isoformat() if item.expires_at else None,
            "sha256": item.sha256,
            "size": item.size,
            "policy_version": item.policy_version,
        }
        for item in evidence
    ]
    body["verification_attempts"] = [
        {
            "attempt_no": item.attempt_no,
            "outcome": item.outcome,
            "assertion_results": item.assertion_results,
            "finished_at": item.finished_at.isoformat() if item.finished_at else None,
        }
        for item in attempts
    ]
    return body


@router.get("/findings/{finding_id}/regression")
def finding_regression(finding_id: str):
    with SessionLocal() as db:
        row = db.execute(
            text(
                f"""select {_COLUMNS} from findings
                    where id = cast(:id as uuid)"""
            ),
            {"id": finding_id},
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="finding not found")
        artifact = db.execute(
            text(
                """select a.storage_key, a.redaction_status, a.sha256
                   from finding_evidence e
                   join artifacts a on a.id = e.artifact_id
                   where e.finding_id = cast(:id as uuid) and e.role = 'trace'"""
            ),
            {"id": finding_id},
        ).first()
    if artifact is None:
        raise HTTPException(status_code=422, detail="trace artifact not found")
    if artifact.redaction_status == "WITHHELD":
        raise HTTPException(status_code=409, detail="trace artifact is withheld")
    try:
        data = MinioArtifactStore().get(artifact.storage_key)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="trace artifact unavailable") from exc
    try:
        import hashlib

        if hashlib.sha256(data).hexdigest() != artifact.sha256:
            raise HTTPException(status_code=422, detail="trace artifact hash mismatch")
        trace = json.loads(data.decode())
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail="trace artifact corrupt") from exc
    finding = serialize(row)
    finding["assertion"] = row.assertion
    try:
        code = render_regression_test(finding, trace)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(
        content=artifact_bytes(code),
        media_type="text/typescript; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="sentinel-{finding_id}.spec.ts"',
            "X-Sentinel-Artifact-Sha256": artifact_digest(code),
        },
    )
