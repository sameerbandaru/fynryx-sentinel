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


@router.post("/runs", status_code=201)
def create(payload: RunIn, request: Request):
    with SessionLocal() as db:
        try:
            run = create_run(
                db,
                request.state.user_id,
                payload.target_url,
                payload.objective,
                payload.mode,
                payload.budget,
            )
            db.commit()
        except (AuthorizationError, AdmissionError) as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return serialize_run(run)


@router.get("/runs")
def list_runs():
    with SessionLocal() as db:
        rows = db.execute(
            text("select id, state, target_url, policy_snapshot, created_at from runs order by created_at desc")
        ).fetchall()
    return [serialize_run(r) for r in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: str):
    with SessionLocal() as db:
        row = db.execute(
            text(
                """select id, state, target_url, policy_snapshot, created_at
                   from runs where id = cast(:id as uuid)"""
            ),
            {"id": run_id},
        ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="run not found")
    return serialize_run(row)


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str):
    with SessionLocal() as db:
        updated = db.execute(
            text(
                """update runs set cancel_requested=true
                   where id = cast(:id as uuid) and finished_at is null
                   returning id"""
            ),
            {"id": run_id},
        ).first()
        db.commit()
    if updated is None:
        raise HTTPException(status_code=404, detail="run not found")
    return {"ok": True}
