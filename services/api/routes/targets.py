"""Authorized targets (read-only for the private MVP)."""

from db.session import SessionLocal
from fastapi import APIRouter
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
def list_targets():
    with SessionLocal() as db:
        rows = db.execute(
            text(
                """select id, project_id, url_pattern, mode, approved_by, approved_at,
                          expires_at, revoked_at, revoked_by, active,
                          (active and revoked_at is null
                           and (expires_at is null or expires_at > now())) as valid
                   from authorized_targets
                   order by approved_at desc nulls last, url_pattern"""
            )
        ).fetchall()
    return [serialize(row) for row in rows]
