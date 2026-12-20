from datetime import UTC

from artifacts.signing import signed_url, verify_signature
from artifacts.storage import MinioArtifactStore
from auth.governance import GovernanceError, require_scope_access
from db.session import SessionLocal
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import text

router = APIRouter()


@router.get("/artifacts/{artifact_id}/url")
def artifact_url(artifact_id: str, request: Request):
    with SessionLocal() as db:
        row = db.execute(
            text(
                """select a.id, a.storage_key, a.redaction_status, a.expires_at,
                          r.project_id
                   from artifacts a join runs r on r.id=a.run_id
                   where a.id = cast(:id as uuid)"""
            ),
            {"id": artifact_id},
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="artifact not found")
        try:
            require_scope_access(db, request, row.project_id)
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="artifact not found")
    if row.redaction_status == "WITHHELD":
        raise HTTPException(status_code=410, detail="artifact withheld")
    if row.expires_at is not None:
        from datetime import datetime

        if row.expires_at <= datetime.now(UTC):
            raise HTTPException(status_code=410, detail="artifact expired")
    url, expires_at = signed_url(str(row.id), row.storage_key)
    return {"url": url, "expires_at": expires_at}


@router.get("/artifacts/{artifact_id}/content")
def artifact_content(
    artifact_id: str,
    request: Request,
    expires: int = Query(...),
    signature: str = Query(..., alias="Signature"),
):
    with SessionLocal() as db:
        row = db.execute(
            text(
                """select a.storage_key, a.redaction_status, a.content_type,
                          r.project_id
                   from artifacts a join runs r on r.id=a.run_id
                   where a.id = cast(:id as uuid)"""
            ),
            {"id": artifact_id},
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="artifact not found")
        try:
            require_scope_access(db, request, row.project_id)
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="artifact not found")
    if row.redaction_status == "WITHHELD":
        raise HTTPException(status_code=410, detail="artifact withheld")
    if not verify_signature(artifact_id, row.storage_key, expires, signature):
        raise HTTPException(status_code=403, detail="invalid or expired signature")
    try:
        data = MinioArtifactStore().get(row.storage_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="artifact content unavailable") from exc
    return Response(content=data, media_type=row.content_type)
