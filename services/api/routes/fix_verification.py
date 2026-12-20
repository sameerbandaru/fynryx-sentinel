from db.session import SessionLocal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.comparisons import ComparisonError
from services.fix_verification import approved_rules_for_run, run_fix_comparison

router = APIRouter()


class FixComparisonIn(BaseModel):
    rule_id: str
    candidate_target_id: str
    reference_target_id: str


@router.get("/runs/{run_id}/approved-rules")
def get_approved_rules(run_id: str):
    with SessionLocal() as db:
        try:
            return approved_rules_for_run(db, run_id)
        except ComparisonError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/findings/{finding_id}/fix-comparisons", status_code=201)
def create_fix_comparison(finding_id: str, body: FixComparisonIn):
    with SessionLocal() as db:
        try:
            result = run_fix_comparison(
                db,
                finding_id,
                body.rule_id,
                body.candidate_target_id,
                body.reference_target_id,
            )
            db.commit()
        except ComparisonError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return result
