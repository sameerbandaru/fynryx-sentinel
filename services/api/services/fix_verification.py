"""Server-side fix-verification workflow.

The client selects authorized targets and a reviewed rule identity only; the
server resolves the rule and targets, derives the required cases, generates the
trusted tests and records the comparison. It never accepts an arbitrary command
or arbitrary test file from the browser.
"""

import hashlib
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from sentinel_runtime.comparisons import (
    build_comparison_payload,
    derive_quantity_cases,
    validate_comparison,
)
from sqlalchemy import text

from services.comparisons import ComparisonError, create_comparison
from services.regression import artifact_digest, render_regression_test


def approved_rules_for_run(db, run_id: str) -> list[dict]:
    row = db.execute(
        text("select policy_snapshot from runs where id=cast(:id as uuid)"),
        {"id": run_id},
    ).first()
    if row is None:
        raise ComparisonError("run not found", 404)
    policy = row.policy_snapshot or {}
    budget = policy.get("budget") or {}
    rules = budget.get("approved_rules") or []
    result = []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        item = dict(rule)
        if rule.get("kind") == "QUANTITY_UNIT_FARE":
            try:
                item["cases"] = derive_quantity_cases(rule)
            except ValueError as exc:
                item["cases"] = []
                item["case_error"] = str(exc)
        result.append(item)
    return result


def _load_target(db, target_id: str):
    row = db.execute(
        text(
            """select id, url_pattern, mode, active, revoked_at, expires_at,
                      (active and revoked_at is null
                       and (expires_at is null or expires_at > now())) as valid
               from authorized_targets where id=cast(:id as uuid)"""
        ),
        {"id": target_id},
    ).first()
    if row is None:
        raise ComparisonError("authorized target not found", 404)
    if not row.valid:
        raise ComparisonError("target is expired, revoked or inactive", 403)
    url = str(row.url_pattern or "")
    if "%" in url or not url.startswith(("http://", "https://")):
        raise ComparisonError(
            "target must be a concrete authorized build URL, not a wildcard pattern",
            422,
        )
    return SimpleNamespace(id=str(row.id), url=url.rstrip("/"))


def _default_runner(test_path: Path, candidate_url: str, reference_url: str) -> dict:
    try:
        from scripts.compare_builds import compare
    except Exception as exc:  # pragma: no cover - deployment dependent
        raise ComparisonError("comparison runner is unavailable", 503) from exc
    return compare(str(test_path), candidate_url, reference_url, attempts=2)


def _case_evidence_ids(case_id: str, attempts: dict) -> list[str]:
    ids = []
    for build in ("candidate", "reference"):
        for index, attempt in enumerate(attempts[build], start=1):
            payload = json.dumps(attempt, sort_keys=True, default=str).encode()
            digest = hashlib.sha256(payload).hexdigest()[:16]
            ids.append(f"measurement:{case_id}:{build}:{index}:{digest}")
    return ids


def run_fix_comparison(
    db,
    finding_id: str,
    rule_id: str,
    candidate_target_id: str,
    reference_target_id: str,
    runner=None,
) -> dict:
    finding = db.execute(
        text(
            """select id, run_id, title, expected, actual, verification_status,
                      evidence_completeness, expectation_status
               from findings where id=cast(:id as uuid)"""
        ),
        {"id": finding_id},
    ).first()
    if finding is None:
        raise ComparisonError("finding not found", 404)
    rules = approved_rules_for_run(db, str(finding.run_id))
    rule = next((item for item in rules if item.get("id") == rule_id), None)
    if rule is None:
        raise ComparisonError("reviewed rule not found for this run", 422)
    if rule.get("kind") != "QUANTITY_UNIT_FARE":
        raise ComparisonError("fix comparison requires a QUANTITY_UNIT_FARE rule", 422)
    try:
        cases = derive_quantity_cases(rule)
    except ValueError as exc:
        raise ComparisonError(f"invalid reviewed rule: {exc}", 422) from exc
    candidate = _load_target(db, candidate_target_id)
    reference = _load_target(db, reference_target_id)
    if candidate.id == reference.id:
        raise ComparisonError("candidate and reference builds must differ", 422)
    run = db.execute(
        text("select target_url from runs where id=cast(:id as uuid)"),
        {"id": str(finding.run_id)},
    ).first()
    runner = runner or _default_runner
    case_results = []
    with tempfile.TemporaryDirectory(prefix="sentinel-fix-") as tmp:
        for case in cases:
            assertion = {
                "kind": "NUMERIC_EQUALS",
                "target": case["result_target"],
                "expected": case["expected"],
            }
            finding_view = {
                "id": f"{finding.id}:{case['case_id']}",
                "run_id": str(finding.run_id),
                "title": finding.title,
                "expected": finding.expected,
                "actual": finding.actual,
                "verification_status": finding.verification_status,
                "evidence_completeness": finding.evidence_completeness,
                "expectation_status": finding.expectation_status,
                "assertion": assertion,
            }
            trace = [
                {
                    "tool": "navigate",
                    "params": {"url": rule["target_url"]},
                    "locator": {
                        "strategy": "role_name",
                        "role": "button",
                        "name": "navigate",
                    },
                    "preconditions": {},
                },
                {
                    "tool": "select_option",
                    "params": {
                        "ref": case["quantity_control"],
                        "value": case["quantity"],
                    },
                    "locator": {
                        "strategy": "role_name",
                        "role": "combobox",
                        "name": case["quantity_control"],
                    },
                    "preconditions": {},
                },
            ]
            code = render_regression_test(finding_view, trace)
            digest = artifact_digest(code)
            spec = Path(tmp) / f"{rule['id']}-q{case['quantity']}.spec.ts"
            spec.write_bytes(code.encode("utf-8"))
            result = runner(spec, candidate.url, reference.url)
            attempts = {
                "candidate": [
                    {
                        "status": run_item.get("status"),
                        "measurement": run_item.get("measurement"),
                        "error": run_item.get("error"),
                    }
                    for run_item in (result.get("candidate_runs") or [])
                ],
                "reference": [
                    {
                        "status": run_item.get("status"),
                        "measurement": run_item.get("measurement"),
                        "error": run_item.get("error"),
                    }
                    for run_item in (result.get("reference_runs") or [])
                ],
            }
            case_results.append(
                {
                    "case_id": case["case_id"],
                    "quantity": case["quantity"],
                    "expected": case["expected"],
                    "test_sha256": digest,
                    "evidence_ids": _case_evidence_ids(case["case_id"], attempts),
                    "attempts": attempts,
                }
            )
    payload = build_comparison_payload(
        rule={k: v for k, v in rule.items() if k != "cases"},
        candidate_build={
            "id": candidate.id,
            "target_url": candidate.url,
        },
        reference_build={
            "id": reference.id,
            "target_url": reference.url,
        },
        environment={
            "browser": "chromium",
            "attempts_per_build": 2,
            "retries": 0,
            "runner": "sentinel-fix-verification",
            "run_target_url": run.target_url if run else None,
        },
        case_results=case_results,
    )
    validation = validate_comparison(payload)
    if validation["problems"]:
        raise ComparisonError("; ".join(validation["problems"]), 422)
    return create_comparison(db, str(finding.run_id), payload)
