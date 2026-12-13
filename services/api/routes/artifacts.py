from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from artifacts.signing import signed_url
from db.session import SessionLocal

router = APIRouter()


@router.get("/artifacts/{artifact_id}/url")
def artifact_url(artifact_id: str):
    with SessionLocal() as db:
        row = db.execute(
            text(
                """select id, storage_key, redaction_status, expires_at
                   from artifacts where id = cast(:id as uuid)"""
            ),
            {"id": artifact_id},
        ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="artifact not found")
    if row.redaction_status == "WITHHELD":
        raise HTTPException(status_code=410, detail="artifact withheld")
    if row.expires_at is not None:
        from datetime import datetime, timezone

        if row.expires_at <= datetime.now(timezone.utc):
            raise HTTPException(status_code=410, detail="artifact expired")
    url, expires_at = signed_url(str(row.id), row.storage_key)
    return {"url": url, "expires_at": expires_at}
