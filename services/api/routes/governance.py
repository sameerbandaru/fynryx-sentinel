from auth.governance import (
    ROLE_ORDER,
    GovernanceError,
    record_audit,
    require_project_role,
    rule_hash,
)
from db.session import SessionLocal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text

router = APIRouter()


class MemberIn(BaseModel):
    user_id: str
    role: str = "viewer"


class RuleIn(BaseModel):
    rule: dict


def _actor(request: Request) -> str:
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise GovernanceError("unauthorized", 401)
    return str(user_id)


def _iso(value):
    return value.isoformat() if value is not None else None


@router.post("/projects/{project_id}/members", status_code=201)
def add_member(project_id: str, body: MemberIn, request: Request):
    if body.role not in ROLE_ORDER:
        raise HTTPException(status_code=422, detail="invalid role")
    with SessionLocal() as db:
        try:
            actor = _actor(request)
            require_project_role(db, actor, project_id, {"approver", "admin"})
            row = db.execute(
                text(
                    """insert into project_members (id, project_id, user_id, role)
                       values (gen_random_uuid(), cast(:p as uuid), cast(:u as uuid), :role)
                       on conflict (project_id, user_id) do update
                       set role=excluded.role, revoked_at=null
                       returning id, project_id, user_id, role, revoked_at, created_at"""
                ),
                {"p": project_id, "u": body.user_id, "role": body.role},
            ).first()
            record_audit(
                db,
                actor,
                "member.added",
                "project_member",
                str(row.id),
                project_id=project_id,
                details={"user_id": body.user_id, "role": body.role},
            )
            db.commit()
        except GovernanceError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {
        "id": str(row.id),
        "project_id": str(row.project_id),
        "user_id": str(row.user_id),
        "role": row.role,
        "revoked_at": _iso(row.revoked_at),
    }


@router.delete("/projects/{project_id}/members/{user_id}")
def revoke_member(project_id: str, user_id: str, request: Request):
    with SessionLocal() as db:
        try:
            actor = _actor(request)
            require_project_role(db, actor, project_id, {"approver", "admin"})
            row = db.execute(
                text(
                    """update project_members set revoked_at=now()
                       where project_id=cast(:p as uuid) and user_id=cast(:u as uuid)
                         and revoked_at is null
                       returning id"""
                ),
                {"p": project_id, "u": user_id},
            ).first()
            if row is None:
                raise GovernanceError("member not found", 404)
            record_audit(
                db,
                actor,
                "member.revoked",
                "project_member",
                str(row.id),
                project_id=project_id,
                details={"user_id": user_id},
            )
            db.commit()
        except GovernanceError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {"revoked": True}


@router.post("/projects/{project_id}/rules", status_code=201)
def submit_rule(project_id: str, body: RuleIn, request: Request):
    if not isinstance(body.rule, dict) or not body.rule.get("id") or not body.rule.get("kind"):
        raise HTTPException(status_code=422, detail="rule requires id and kind")
    with SessionLocal() as db:
        try:
            actor = _actor(request)
            require_project_role(db, actor, project_id, {"author", "approver", "admin"})
            digest = rule_hash(body.rule)
            row = db.execute(
                text(
                    """insert into rule_approvals
                       (id, project_id, rule_id, rule_hash, rule, author_id, status)
                       values (gen_random_uuid(), cast(:p as uuid), :rid, :hash,
                               cast(:rule as jsonb), cast(:a as uuid), 'pending')
                       returning id, rule_id, status, rule_hash, created_at"""
                ),
                {
                    "p": project_id,
                    "rid": str(body.rule["id"]),
                    "hash": digest,
                    "rule": __import__("json").dumps(body.rule),
                    "a": actor,
                },
            ).first()
            record_audit(
                db,
                actor,
                "rule.submitted",
                "rule_approval",
                str(row.id),
                project_id=project_id,
                details={"rule_id": row.rule_id, "rule_hash": digest},
            )
            db.commit()
        except GovernanceError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {
        "id": str(row.id),
        "rule_id": row.rule_id,
        "status": row.status,
        "rule_hash": row.rule_hash,
    }


@router.post("/projects/{project_id}/rules/{approval_id}/approve")
def approve_rule(project_id: str, approval_id: str, request: Request):
    with SessionLocal() as db:
        try:
            actor = _actor(request)
            require_project_role(db, actor, project_id, {"approver", "admin"})
            approval = db.execute(
                text(
                    """select id, rule_id, author_id, status from rule_approvals
                       where id=cast(:id as uuid) and project_id=cast(:p as uuid)"""
                ),
                {"id": approval_id, "p": project_id},
            ).first()
            if approval is None:
                raise GovernanceError("rule approval not found", 404)
            if str(approval.author_id) == actor:
                raise GovernanceError("rule author cannot approve their own rule", 403)
            if approval.status != "pending":
                raise GovernanceError("rule is already decided", 409)
            db.execute(
                text(
                    """update rule_approvals
                       set status='approved', approver_id=cast(:a as uuid), decided_at=now()
                       where id=cast(:id as uuid)"""
                ),
                {"id": approval_id, "a": actor},
            )
            record_audit(
                db,
                actor,
                "rule.approved",
                "rule_approval",
                approval_id,
                project_id=project_id,
                details={"rule_id": approval.rule_id, "author_id": str(approval.author_id)},
            )
            db.commit()
        except GovernanceError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {"id": approval_id, "status": "approved"}


@router.get("/projects/{project_id}/rules")
def list_rules(project_id: str, request: Request):
    with SessionLocal() as db:
        try:
            actor = _actor(request)
            require_project_role(db, actor, project_id, set(ROLE_ORDER))
            rows = db.execute(
                text(
                    """select id, rule_id, rule_hash, status, author_id, approver_id,
                              created_at, decided_at
                       from rule_approvals where project_id=cast(:p as uuid)
                       order by created_at desc"""
                ),
                {"p": project_id},
            ).fetchall()
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return [
        {
            "id": str(row.id),
            "rule_id": row.rule_id,
            "rule_hash": row.rule_hash,
            "status": row.status,
            "author_id": str(row.author_id),
            "approver_id": str(row.approver_id) if row.approver_id else None,
            "created_at": _iso(row.created_at),
            "decided_at": _iso(row.decided_at),
        }
        for row in rows
    ]


@router.get("/projects/{project_id}/audit")
def list_audit(project_id: str, request: Request):
    with SessionLocal() as db:
        try:
            actor = _actor(request)
            require_project_role(db, actor, project_id, set(ROLE_ORDER))
            rows = db.execute(
                text(
                    """select id, actor_id, action, resource_type, resource_id, details,
                              created_at
                       from audit_events where project_id=cast(:p as uuid)
                       order by created_at, id"""
                ),
                {"p": project_id},
            ).fetchall()
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return [
        {
            "id": str(row.id),
            "actor_id": str(row.actor_id) if row.actor_id else None,
            "action": row.action,
            "resource_type": row.resource_type,
            "resource_id": row.resource_id,
            "details": row.details,
            "created_at": _iso(row.created_at),
        }
        for row in rows
    ]


@router.delete("/runs/{run_id}")
def delete_run(run_id: str, request: Request):
    with SessionLocal() as db:
        try:
            actor = _actor(request)
            run = db.execute(
                text("select id, project_id from runs where id=cast(:id as uuid)"),
                {"id": run_id},
            ).first()
            if run is None:
                raise GovernanceError("run not found", 404)
            require_project_role(
                db, actor, str(run.project_id), {"author", "approver", "admin"}
            )
            db.execute(
                text("delete from runs where id=cast(:id as uuid)"), {"id": run_id}
            )
            record_audit(
                db,
                actor,
                "run.deleted",
                "run",
                run_id,
                project_id=str(run.project_id),
                details={},
            )
            db.commit()
        except GovernanceError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {"deleted": True}
