from db.session import SessionLocal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.comparisons import ComparisonError, create_comparison, list_comparisons

router = APIRouter()


class ComparisonIn(BaseModel):
    payload: dict
    parent_comparison_id: str | None = None


@router.post("/runs/{run_id}/comparisons", status_code=201)
def create(run_id: str, body: ComparisonIn):
    with SessionLocal() as db:
        try:
            result = create_comparison(
                db, run_id, body.payload, body.parent_comparison_id
            )
            db.commit()
        except ComparisonError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return result


@router.get("/runs/{run_id}/comparisons")
def list_for_run(run_id: str):
    with SessionLocal() as db:
        return list_comparisons(db, run_id)
