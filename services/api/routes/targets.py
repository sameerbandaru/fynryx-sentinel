"""Authorized targets (read-only for the private MVP)."""

from auth.governance import GovernanceError, scoped_project_id
from db.session import SessionLocal
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text

router = APIRouter()


def _iso(value):
    return value.isoformat() if value is not None else None


def _status(row) -> str:
    if not row.active:
        return "INACTIVE"
    if row.revoked_at is not None:
        return "REVOKED"
    if row.expires_at is not None and not row.valid:
        return "EXPIRED"
    return "ACTIVE"


def serialize(row):
    return {
        "id": str(row.id),
        "project_id": str(row.project_id),
        "url_pattern": row.url_pattern,
        "mode": row.mode,
        "approved_by": row.approved_by,
        "approved_at": _iso(row.approved_at),
        "expires_at": _iso(row.expires_at),
        "revoked_at": _iso(row.revoked_at),
        "revoked_by": row.revoked_by,
        "active": row.active,
        "valid": bool(row.valid),
        "status": _status(row),
    }


@router.get("/targets")
def list_targets(request: Request):
    with SessionLocal() as db:
        try:
            scope = scoped_project_id(db, request)
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        sql = """select id, project_id, url_pattern, mode, approved_by, approved_at,
                          expires_at, revoked_at, revoked_by, active,
                          (active and revoked_at is null
                           and (expires_at is null or expires_at > now())) as valid
                   from authorized_targets"""
        params = {}
        if scope:
            sql += " where project_id=cast(:p as uuid)"
            params["p"] = scope
        sql += " order by approved_at desc nulls last, url_pattern"
        rows = db.execute(text(sql), params).fetchall()
    return [serialize(row) for row in rows]
