from auth.governance import GovernanceError
from db.session import SessionLocal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from services.plane_integration import (
    IntegrationError,
    list_plane_links,
    resolve_finding_in_plane,
    sync_run_to_plane,
)

router = APIRouter()


class PlaneSyncIn(BaseModel):
    comparison_id: str | None = None


def _actor(request: Request) -> str:
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=401, detail="unauthorized")
    return str(user_id)


@router.post("/runs/{run_id}/integrations/plane/sync")
def sync_run(run_id: str, request: Request, body: PlaneSyncIn | None = None):
    with SessionLocal() as db:
        try:
            result = sync_run_to_plane(
                db,
                _actor(request),
                run_id,
                comparison_id=body.comparison_id if body else None,
            )
            db.commit()
        except (IntegrationError, GovernanceError) as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return result


@router.post("/findings/{finding_id}/integrations/plane/resolve")
def resolve_finding(finding_id: str, request: Request):
    with SessionLocal() as db:
        try:
            result = resolve_finding_in_plane(db, _actor(request), finding_id)
            db.commit()
        except (IntegrationError, GovernanceError) as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return result


@router.get("/projects/{project_id}/integrations/plane/links")
def get_plane_links(project_id: str, request: Request):
    with SessionLocal() as db:
        try:
            return list_plane_links(db, _actor(request), project_id)
        except (IntegrationError, GovernanceError) as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
