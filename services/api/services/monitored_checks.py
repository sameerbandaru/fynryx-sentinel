"""Reusable monitored regression checks."""

import json
import tempfile
from pathlib import Path

from auth.governance import record_audit
from sentinel_runtime.comparisons import derive_quantity_cases
from sqlalchemy import text

from services.comparisons import ComparisonError
from services.fix_verification import (
    _default_runner,
    _load_target,
    approved_rules_for_run,
)
from services.regression import artifact_digest, render_regression_test


def _iso(value):
    return value.isoformat() if value is not None else None


def serialize_check(row) -> dict:
    return {
        "id": str(row.id),
        "project_id": str(row.project_id) if row.project_id else None,
        "finding_id": str(row.finding_id) if row.finding_id else None,
        "run_id": str(row.run_id) if row.run_id else None,
        "name": row.name,
        "owner": row.owner,
        "rule": row.rule,
        "candidate_target_id": (
            str(row.candidate_target_id) if row.candidate_target_id else None
        ),
        "reference_target_id": (
            str(row.reference_target_id) if row.reference_target_id else None
        ),
        "status": row.status,
        "first_failure_at": _iso(row.first_failure_at),
        "last_pass_at": _iso(row.last_pass_at),
        "last_run_at": _iso(row.last_run_at),
        "recurrence_count": row.recurrence_count,
        "last_result": row.last_result,
        "created_at": _iso(row.created_at),
    }


def create_check(
    db,
    finding_id: str,
    name: str,
    owner: str | None,
    rule_id: str,
    candidate_target_id: str,
    reference_target_id: str,
) -> dict:
    finding = db.execute(
        text(
            """select f.id, f.run_id, r.project_id
               from findings f join runs r on r.id=f.run_id
               where f.id=cast(:id as uuid)"""
        ),
        {"id": finding_id},
    ).first()
    if finding is None:
        raise ComparisonError("finding not found", 404)
    rules = approved_rules_for_run(db, str(finding.run_id))
    rule = next((item for item in rules if item.get("id") == rule_id), None)
    if rule is None:
        raise ComparisonError("reviewed rule not found for this run", 422)
    candidate = _load_target(db, candidate_target_id)
    reference = _load_target(db, reference_target_id)
    if candidate.id == reference.id:
        raise ComparisonError("candidate and reference builds must differ", 422)
    stored_rule = {k: v for k, v in rule.items() if k != "cases"}
    row = db.execute(
        text(
            """insert into monitored_checks
               (id, project_id, finding_id, run_id, name, owner, rule,
                candidate_target_id, reference_target_id, status,
                first_failure_at, recurrence_count)
               values (gen_random_uuid(), :p, :f, :r, :name, :owner,
                       cast(:rule as jsonb), cast(:c as uuid), cast(:ref as uuid),
                       'open', now(), 0)
               returning id, project_id, finding_id, run_id, name, owner, rule,
                         candidate_target_id, reference_target_id, status,
                         first_failure_at, last_pass_at, last_run_at,
                         recurrence_count, last_result, created_at"""
        ),
        {
            "p": str(finding.project_id),
            "f": finding_id,
            "r": str(finding.run_id),
            "name": name,
            "owner": owner,
            "rule": json.dumps(stored_rule),
            "c": candidate.id,
            "ref": reference.id,
        },
    ).first()
    record_audit(
        db,
        None,
        "monitored_check.created",
        "monitored_check",
        str(row.id),
        project_id=str(finding.project_id),
        details={"rule_id": rule_id, "name": name},
    )
    return serialize_check(row)


def run_check(db, check_id: str, runner=None) -> dict:
    check = db.execute(
        text(
            """select id, project_id, finding_id, run_id, name, owner, rule,
                      candidate_target_id, reference_target_id, status,
                      first_failure_at, last_pass_at, last_run_at,
                      recurrence_count, last_result, created_at
               from monitored_checks where id=cast(:id as uuid)"""
        ),
        {"id": check_id},
    ).first()
    if check is None:
        raise ComparisonError("monitored check not found", 404)
    rule = check.rule
    cases = derive_quantity_cases(rule)
    candidate = _load_target(db, str(check.candidate_target_id))
    reference = _load_target(db, str(check.reference_target_id))
    runner = runner or _default_runner
    results = []
    any_defect = False
    all_pass = True
    with tempfile.TemporaryDirectory(prefix="sentinel-monitor-") as tmp:
        for case in cases:
            assertion = {
                "kind": "NUMERIC_EQUALS",
                "target": case["result_target"],
                "expected": case["expected"],
            }
            finding_view = {
                "id": f"{check.id}:{case['case_id']}",
                "run_id": str(check.run_id),
                "title": check.name,
                "expected": case["expected"],
                "actual": "monitored",
                "verification_status": "CONFIRMED",
                "evidence_completeness": "COMPLETE",
                "expectation_status": "VALIDATED",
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
            spec = Path(tmp) / f"{rule['id']}-q{case['quantity']}.spec.ts"
            spec.write_bytes(code.encode("utf-8"))
            result = runner(spec, candidate.url, reference.url)
            candidate_runs = result.get("candidate_runs") or []
            reference_runs = result.get("reference_runs") or []
            defect = (
                len(candidate_runs) == 2
                and len(reference_runs) == 2
                and all(item.get("status") == "assertion_failed" for item in candidate_runs)
                and all(item.get("status") == "passed" for item in reference_runs)
            )
            passed = (
                len(candidate_runs) == 2
                and len(reference_runs) == 2
                and all(item.get("status") == "passed" for item in candidate_runs)
                and all(item.get("status") == "passed" for item in reference_runs)
            )
            if defect:
                any_defect = True
            if not passed:
                all_pass = False
            results.append(
                {
                    "case_id": case["case_id"],
                    "expected": case["expected"],
                    "test_sha256": artifact_digest(code),
                    "decision": "DEFECT" if defect else ("PASS" if passed else "INCONCLUSIVE"),
                    "candidate_runs": candidate_runs,
                    "reference_runs": reference_runs,
                }
            )
    if any_defect:
        recurrence = int(check.recurrence_count or 0)
        if check.first_failure_at is not None and check.status == "passing":
            recurrence += 1
        db.execute(
            text(
                """update monitored_checks
                   set status='open',
                       first_failure_at=coalesce(first_failure_at, now()),
                       last_run_at=now(),
                       recurrence_count=:rec,
                       last_result=cast(:res as jsonb)
                   where id=cast(:id as uuid)"""
            ),
            {
                "rec": recurrence,
                "res": json.dumps({"decision": "DEFECT", "cases": results}),
                "id": check_id,
            },
        )
    elif all_pass:
        db.execute(
            text(
                """update monitored_checks
                   set status='passing', last_pass_at=now(), last_run_at=now(),
                       last_result=cast(:res as jsonb)
                   where id=cast(:id as uuid)"""
            ),
            {"res": json.dumps({"decision": "PASS", "cases": results}), "id": check_id},
        )
    else:
        db.execute(
            text(
                """update monitored_checks
                   set status='inconclusive', last_run_at=now(),
                       last_result=cast(:res as jsonb)
                   where id=cast(:id as uuid)"""
            ),
            {
                "res": json.dumps({"decision": "INCONCLUSIVE", "cases": results}),
                "id": check_id,
            },
        )
    row = db.execute(
        text(
            """select id, project_id, finding_id, run_id, name, owner, rule,
                      candidate_target_id, reference_target_id, status,
                      first_failure_at, last_pass_at, last_run_at,
                      recurrence_count, last_result, created_at
               from monitored_checks where id=cast(:id as uuid)"""
        ),
        {"id": check_id},
    ).first()
    return serialize_check(row)


def list_checks(db, project_id: str | None = None) -> list[dict]:
    sql = """select id, project_id, finding_id, run_id, name, owner, rule,
                    candidate_target_id, reference_target_id, status,
                    first_failure_at, last_pass_at, last_run_at,
                    recurrence_count, last_result, created_at
             from monitored_checks"""
    params = {}
    if project_id:
        sql += " where project_id=cast(:p as uuid)"
        params["p"] = project_id
    sql += " order by created_at desc"
    rows = db.execute(text(sql), params).fetchall()
    return [serialize_check(row) for row in rows]
