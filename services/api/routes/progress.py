from db.session import SessionLocal
from fastapi import APIRouter, HTTPException
from sqlalchemy import text

router = APIRouter()


def _iso(value):
    return value.isoformat() if value is not None else None


@router.get("/runs/{run_id}/progress")
def run_progress(run_id: str):
    with SessionLocal() as db:
        run = db.execute(
            text(
                """select state, termination_reason, target_url, objective,
                          policy_snapshot->>'mode' as mode,
                          created_at, started_at, finished_at,
                          budget_limit_units, budget_spent_units, budget_reserved_units
                   from runs
                   where id=cast(:id as uuid)"""
            ),
            {"id": run_id},
        ).first()
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        agents = db.execute(
            text(
                """select role, state, heartbeat_at, usage from agent_executions
                   where run_id=cast(:id as uuid)
                   order by role"""
            ),
            {"id": run_id},
        ).fetchall()
        journeys = db.execute(
            text(
                """select id, discovered_by, status, routes, steps
                   from journeys
                   where run_id=cast(:id as uuid)
                   order by id"""
            ),
            {"id": run_id},
        ).fetchall()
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
        "target_url": run.target_url,
        "objective": run.objective,
        "mode": run.mode,
        "created_at": _iso(run.created_at),
        "started_at": _iso(run.started_at),
        "finished_at": _iso(run.finished_at),
        "budget": {
            "limit_units": run.budget_limit_units,
            "spent_units": run.budget_spent_units,
            "reserved_units": run.budget_reserved_units,
        },
        "agents": [
            {
                "role": a.role,
                "state": a.state,
                "heartbeat_at": _iso(a.heartbeat_at),
                "usage": a.usage or {},
            }
            for a in agents
        ],
        "journeys": [
            {
                "id": str(j.id),
                "discovered_by": j.discovered_by,
                "status": j.status,
                "routes": j.routes or [],
                "step_count": len(j.steps or []),
            }
            for j in journeys
        ],
        "journeys_count": len(journeys),
        "candidates_count": candidates,
        "confirmed_count": confirmed,
        "termination_reason": run.termination_reason,
    }
