"""Report export endpoints: immutable snapshot as JSON or Markdown."""

from db.session import SessionLocal
from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import text

router = APIRouter()


def _latest_report(db, run_id):
    row = db.execute(
        text(
            """select id, run_id, version, status, snapshot, generated_at
               from run_reports
               where run_id=cast(:r as uuid)
               order by version desc
               limit 1"""
        ),
        {"r": run_id},
    ).first()
    if row is None:
        return None
    return row


def _markdown(snapshot) -> str:
    lines = [
        f"# Run {snapshot.get('run_id', '')} report",
        "",
        f"- State: {snapshot.get('state', '')}",
        f"- Termination reason: {snapshot.get('termination_reason') or 'none'}",
        f"- Partial: {'yes' if snapshot.get('partial') else 'no'}",
        "",
        "## Findings",
        "",
    ]
    findings = snapshot.get("findings") or []
    if not findings:
        lines.append("No findings recorded.")
    for finding in findings:
        lines.extend(
            [
                f"### Finding {finding.get('id', '')}",
                "",
                f"- Verification: {finding.get('verification_status', '')}",
                f"- Evidence: {finding.get('evidence_completeness', '')}",
                f"- Release eligible: "
                f"{'yes' if finding.get('release_eligible') else 'no'}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


@router.get("/runs/{run_id}/report")
def report_json(run_id: str):
    with SessionLocal() as db:
        row = _latest_report(db, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="report not generated")
    return row.snapshot


@router.get("/runs/{run_id}/report.md", response_class=PlainTextResponse)
def report_markdown(run_id: str):
    with SessionLocal() as db:
        row = _latest_report(db, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="report not generated")
    return PlainTextResponse(
        _markdown(row.snapshot), media_type="text/markdown; charset=utf-8"
    )
