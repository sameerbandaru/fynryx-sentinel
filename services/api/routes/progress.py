from db.session import SessionLocal
from fastapi import APIRouter, HTTPException
from sqlalchemy import text

router = APIRouter()


@router.get("/runs/{run_id}/progress")
def run_progress(run_id: str):
    with SessionLocal() as db:
        run = db.execute(
            text(
                """select state, termination_reason from runs
                   where id=cast(:id as uuid)"""
            ),
            {"id": run_id},
        ).first()
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        agents = db.execute(
            text(
                """select role, state from agent_executions
                   where run_id=cast(:id as uuid)"""
            ),
            {"id": run_id},
        ).fetchall()
        journeys = db.execute(
            text("select count(*) from journeys where run_id=cast(:id as uuid)"),
            {"id": run_id},
        ).scalar()
        candidates = db.execute(
            text("select count(*) from findings where run_id=cast(:id as uuid)"),
            {"id": run_id},
        ).scalar()
        confirmed = db.execute(
            text(
                """select count(*) from findings
                   where run_id=cast(:id as uuid) and release_eligible=true"""
            ),
            {"id": run_id},
        ).scalar()
    return {
        "run_id": run_id,
        "state": run.state,
        "agents": [{"role": a.role, "state": a.state} for a in agents],
        "journeys_count": journeys,
        "candidates_count": candidates,
        "confirmed_count": confirmed,
        "termination_reason": run.termination_reason,
    }
