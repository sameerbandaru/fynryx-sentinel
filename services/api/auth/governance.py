"""Project membership, scoped access and audit helpers."""

import hashlib
import json

from sqlalchemy import text

ROLE_ORDER = {"viewer": 1, "author": 2, "approver": 3, "admin": 4}


class GovernanceError(Exception):
    def __init__(self, message: str, status: int = 403):
        super().__init__(message)
        self.status = status


def project_role(db, user_id, project_id) -> str | None:
    row = db.execute(
        text(
            """select role from project_members
               where project_id=cast(:p as uuid) and user_id=cast(:u as uuid)
                 and revoked_at is null"""
        ),
        {"p": project_id, "u": user_id},
    ).first()
    return row.role if row else None


def require_project_role(db, user_id, project_id, allowed: set[str]) -> str:
    role = project_role(db, user_id, project_id)
    if role is None or role not in allowed:
        raise GovernanceError("project access denied", 403)
    return role


def scoped_project_id(db, request) -> str | None:
    header = request.headers.get("x-project-id")
    if not header:
        return None
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise GovernanceError("unauthorized", 401)
    require_project_role(db, user_id, header, set(ROLE_ORDER))
    return header


def require_scope_access(db, request, project_id) -> None:
    header = request.headers.get("x-project-id")
    if not header:
        return
    scope = scoped_project_id(db, request)
    if scope is None or str(project_id) != str(scope):
        raise GovernanceError("resource not found in project scope", 404)


def record_audit(
    db,
    actor_id,
    action: str,
    resource_type: str,
    resource_id: str | None,
    project_id: str | None = None,
    details: dict | None = None,
) -> None:
    db.execute(
        text(
            """insert into audit_events
               (id, project_id, actor_id, action, resource_type, resource_id, details)
               values (gen_random_uuid(), cast(:p as uuid), cast(:a as uuid),
                       :action, :rtype, :rid, cast(:details as jsonb))"""
        ),
        {
            "p": project_id,
            "a": str(actor_id) if actor_id else None,
            "action": action,
            "rtype": resource_type,
            "rid": resource_id,
            "details": json.dumps(details or {}),
        },
    )


def rule_hash(rule: dict) -> str:
    return hashlib.sha256(
        json.dumps(rule, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
