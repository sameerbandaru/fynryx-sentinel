from auth.governance import GovernanceError, scoped_project_id
from db.session import SessionLocal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from services.comparisons import ComparisonError
from services.monitored_checks import create_check, list_checks, run_check

router = APIRouter()


class CheckIn(BaseModel):
    name: str
    owner: str | None = None
    rule_id: str
    candidate_target_id: str
    reference_target_id: str


@router.post("/findings/{finding_id}/monitored-checks", status_code=201)
def create(finding_id: str, body: CheckIn):
    with SessionLocal() as db:
        try:
            result = create_check(
                db,
                finding_id,
                body.name,
                body.owner,
                body.rule_id,
                body.candidate_target_id,
                body.reference_target_id,
            )
            db.commit()
        except ComparisonError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return result


@router.get("/monitored-checks")
def list_all(request: Request):
    with SessionLocal() as db:
        try:
            scope = scoped_project_id(db, request)
        except GovernanceError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        return list_checks(db, scope)


@router.post("/monitored-checks/{check_id}/run")
def run(check_id: str):
    with SessionLocal() as db:
        try:
            result = run_check(db, check_id)
            db.commit()
        except ComparisonError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return result
