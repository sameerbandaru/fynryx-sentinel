from auth.governance import (
    GovernanceError,
    require_scope_access,
    scoped_project_id,
)
from db.session import SessionLocal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from services.runs import AdmissionError, AuthorizationError, create_run, serialize_run
from sqlalchemy import text

router = APIRouter()


class RunIn(BaseModel):
    target_url: str
    objective: str
    mode: str | None = None
    budget: dict | None = None
    approved_rules: list[dict] | None = None


@router.post("/runs", status_code=201)
def create(payload: RunIn, request: Request):
    with SessionLocal() as db:
        try:
            scope = scoped_project_id(db, request)
            run = create_run(
                db,
                request.state.user_id,
                payload.target_url,
                payload.objective,
                payload.mode,
                payload.budget,
                payload.approved_rules,
                project_id=scope,
            )
            db.commit()
        except (AuthorizationError, AdmissionError) as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        except GovernanceError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return serialize_run(run)


@router.get("/runs")
def list_runs(request: Request):
    with SessionLocal() as db:
        try:
            scope = scoped_project_id(db, request)
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        sql = """select id, state, target_url, objective, policy_snapshot, created_at
                 from runs"""
        params = {}
        if scope:
            sql += " where project_id=cast(:p as uuid)"
            params["p"] = scope
        sql += " order by created_at desc"
        rows = db.execute(text(sql), params).fetchall()
    return [serialize_run(r) for r in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: str, request: Request):
    with SessionLocal() as db:
        row = db.execute(
            text(
                """select id, project_id, state, target_url, objective, policy_snapshot,
                          created_at
                   from runs where id = cast(:id as uuid)"""
            ),
            {"id": run_id},
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="run not found")
        try:
            require_scope_access(db, request, row.project_id)
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return serialize_run(row)


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str, request: Request):
    with SessionLocal() as db:
        row = db.execute(
            text(
                """select id, project_id, state from runs
                   where id = cast(:id as uuid) and finished_at is null"""
            ),
            {"id": run_id},
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="run not found")
        try:
            require_scope_access(db, request, row.project_id)
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        if row.state == "QUEUED":
            # A queued run has no active worker; cancel it immediately.
            db.execute(
                text(
                    """update runs
                       set cancel_requested=true, state='CANCELLED',
                           termination_reason='USER_CANCELLED', finished_at=now()
                       where id = cast(:id as uuid) and state='QUEUED'"""
                ),
                {"id": run_id},
            )
            db.execute(
                text(
                    """insert into run_transitions
                       (id, run_id, from_state, to_state, reason, actor)
                       values (gen_random_uuid(), cast(:id as uuid),
                               'QUEUED', 'CANCELLED', 'USER_CANCELLED', 'api')"""
                ),
                {"id": run_id},
            )
        else:
            db.execute(
                text("update runs set cancel_requested=true where id = cast(:id as uuid)"),
                {"id": run_id},
            )
        db.commit()
    return {"ok": True}
