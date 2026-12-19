"""Report export endpoints: immutable snapshot as JSON or Markdown."""

from db.session import SessionLocal
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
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
    ]
    if snapshot.get("target_url"):
        lines.append(f"- Target: {snapshot['target_url']}")
    if snapshot.get("objective"):
        lines.append(f"- Objective: {snapshot['objective']}")
    if snapshot.get("mode"):
        lines.append(f"- Mode: {snapshot['mode']}")
    budget = snapshot.get("budget") or {}
    if budget:
        lines.append(
            f"- Budget: {budget.get('spent_units', 0)} / {budget.get('limit_units', 0)} units"
        )
    executions = snapshot.get("executions") or []
    if executions:
        lines.extend(["", "## Agents", ""])
        for execution in executions:
            usage = execution.get("usage") or {}
            detail = ""
            if usage:
                detail = (
                    f" — {usage.get('calls', 0)} calls, "
                    f"{usage.get('input_tokens', 0)} input tokens, "
                    f"{usage.get('output_tokens', 0)} output tokens, "
                    f"{usage.get('cost_units', 0)} units"
                )
            lines.append(
                f"- {execution.get('role', '')}: {execution.get('state', '')}{detail}"
            )
    lines.extend(["", "## Findings", ""])
    findings = snapshot.get("findings") or []
    if not findings:
        lines.append("No findings recorded.")
    for finding in findings:
        lines.extend(
            [
                f"### Finding {finding.get('id', '')}",
                "",
                f"- Title: {finding.get('title', '')}",
                f"- Category: {finding.get('category', '')}",
                f"- Severity: {finding.get('severity', '')}",
                f"- Confidence: {finding.get('confidence', '')}",
                f"- Verification: {finding.get('verification_status', '')}",
                f"- Evidence: {finding.get('evidence_completeness', '')}",
                f"- Expectation: {finding.get('expectation_status', 'UNREVIEWED')}",
                f"- Release eligible: "
                f"{'yes' if finding.get('release_eligible') else 'no'}",
                f"- Verification reason: {finding.get('verification_reason') or 'none'}",
                f"- Expected: {finding.get('expected', '')}",
                f"- Actual: {finding.get('actual', '')}",
            ]
        )
        routes = finding.get("routes") or []
        if routes:
            lines.append(f"- Routes: {', '.join(str(route) for route in routes)}")
        elements = finding.get("elements") or []
        if elements:
            lines.append(f"- Elements: {', '.join(str(el) for el in elements)}")
        if finding.get("failure_signature"):
            lines.append(f"- Failure signature: {finding['failure_signature']}")
        attempts = finding.get("verification_attempts") or []
        if attempts:
            lines.extend(["", "#### Verification attempts", ""])
            for attempt in attempts:
                lines.append(
                    f"- Attempt {attempt.get('attempt_no')}: {attempt.get('outcome')}"
                )
        evidence = finding.get("evidence") or []
        if evidence:
            lines.extend(["", "#### Evidence", ""])
            for item in evidence:
                digest = item.get("sha256") or ""
                suffix = f" sha256={digest}" if digest else ""
                lines.append(
                    f"- {item.get('role')}: {item.get('kind')} "
                    f"({item.get('redaction_status')}){suffix}"
                )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _sarif(snapshot) -> dict:
    findings = snapshot.get("findings") or []
    categories = sorted({finding.get("category") or "FUNCTIONAL" for finding in findings})
    rules = [
        {
            "id": f"sentinel/{category.lower()}",
            "name": category.replace("_", " ").title(),
            "shortDescription": {
                "text": f"{category} defect verified by deterministic trace replay"
            },
        }
        for category in categories
    ]
    results = []
    for finding in findings:
        category = finding.get("category") or "FUNCTIONAL"
        if finding.get("release_eligible"):
            level = "error"
        elif finding.get("verification_status") == "CONFIRMED":
            level = "warning"
        else:
            level = "note"
        routes = finding.get("routes") or ["unknown"]
        results.append(
            {
                "ruleId": f"sentinel/{category.lower()}",
                "level": level,
                "message": {
                    "text": (
                        f"{finding.get('title', '')}. "
                        f"Expected: {finding.get('expected', '')} "
                        f"Actual: {finding.get('actual', '')}"
                    )
                },
                "locations": [
                    {"physicalLocation": {"artifactLocation": {"uri": str(route)}}}
                    for route in routes
                ],
                "fingerprints": {
                    "sentinel/failure_signature": finding.get("failure_signature")
                    or finding.get("id", "")
                },
                "properties": {
                    "findingId": finding.get("id"),
                    "verificationStatus": finding.get("verification_status"),
                    "evidenceCompleteness": finding.get("evidence_completeness"),
                    "releaseEligible": bool(finding.get("release_eligible")),
                    "severity": finding.get("severity"),
                    "confidence": finding.get("confidence"),
                    "evidence": finding.get("evidence") or [],
                },
            }
        )
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "Fynryx Sentinel",
                        "informationUri": "https://sentinel.fynryx.com",
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }


@router.get("/runs/{run_id}/report.sarif")
def report_sarif(run_id: str):
    with SessionLocal() as db:
        row = _latest_report(db, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="report not generated")
    return JSONResponse(_sarif(row.snapshot), media_type="application/sarif+json")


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
