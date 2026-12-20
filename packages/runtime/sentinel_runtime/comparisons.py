"""Versioned comparison records for release decisions.

A comparison binds a reviewed rule and its derived required cases to two builds,
paired attempts, test digests, evidence IDs and environment identity. Validation
is pure and shared by the API, finalizer and CI gate.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

COMPARISON_VERSION = 1
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _number(value):
    try:
        return Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError):
        return None


def derive_quantity_cases(rule: dict) -> list[dict]:
    if not isinstance(rule, dict) or rule.get("kind") != "QUANTITY_UNIT_FARE":
        raise ValueError("comparison requires a QUANTITY_UNIT_FARE rule")
    rule_id = rule.get("id")
    unit_fare = _number(rule.get("unit_fare"))
    if not isinstance(rule_id, str) or not rule_id.strip():
        raise ValueError("rule id is required")
    if unit_fare is None or unit_fare <= 0:
        raise ValueError("unit_fare must be a positive decimal")
    precision = rule.get("precision", 2)
    if isinstance(precision, bool) or not isinstance(precision, int) or not 0 <= precision <= 4:
        raise ValueError("precision must be an integer between 0 and 4")
    options = rule.get("options")
    if not isinstance(options, list) or not 1 <= len(options) <= 4:
        raise ValueError("rule options must contain 1 to 4 quantities")
    max_cases = rule.get("max_cases", 4)
    if isinstance(max_cases, bool) or not isinstance(max_cases, int) or not 1 <= max_cases <= 4:
        raise ValueError("rule max_cases must be 1..4")
    quantum = Decimal(1).scaleb(-precision)
    cases = []
    seen = set()
    for raw in options[:max_cases]:
        quantity = _number(raw)
        if quantity is None or quantity <= 0 or quantity in seen:
            raise ValueError("rule options must be unique positive quantities")
        seen.add(quantity)
        expected = format((unit_fare * quantity).quantize(quantum), "f")
        cases.append(
            {
                "case_id": f"{rule_id}:q={raw}",
                "quantity": str(raw),
                "expected": expected,
                "quantity_control": rule.get("quantity_control", ""),
                "result_target": rule.get("result_target", ""),
                "route": rule.get("route", ""),
                "promotion_condition": rule.get("promotion_condition", "none"),
            }
        )
    return cases


def required_case_ids_from_rule(rule: dict) -> list[str]:
    if not isinstance(rule, dict) or rule.get("kind") != "QUANTITY_UNIT_FARE":
        raise ValueError("comparison requires a QUANTITY_UNIT_FARE rule")
    rule_id = rule.get("id")
    options = rule.get("options")
    if not isinstance(rule_id, str) or not rule_id.strip():
        raise ValueError("rule id is required")
    if not isinstance(options, list) or not 1 <= len(options) <= 4:
        raise ValueError("rule options must contain 1 to 4 quantities")
    max_cases = rule.get("max_cases", 4)
    if isinstance(max_cases, bool) or not isinstance(max_cases, int) or not 1 <= max_cases <= 4:
        raise ValueError("rule max_cases must be 1..4")
    seen = set()
    case_ids = []
    for raw in options[:max_cases]:
        q = _number(raw)
        if q is None or q <= 0 or q in seen:
            raise ValueError("rule options must be unique positive quantities")
        seen.add(q)
        case_ids.append(f"{rule_id}:q={raw}")
    return case_ids


def _attempt_valid(attempt: dict, expected_status: str | None = None) -> str | None:
    if not isinstance(attempt, dict):
        return "attempt must be an object"
    status = attempt.get("status")
    if status not in {"passed", "assertion_failed"}:
        return f"attempt status is not decisive: {status!r}"
    measurement = attempt.get("measurement")
    if not isinstance(measurement, dict):
        return "attempt measurement is missing"
    outcome = measurement.get("outcome")
    if status == "passed" and outcome != "MET":
        return "passed attempt measurement is not MET"
    if status == "assertion_failed" and outcome != "VIOLATED":
        return "failed attempt measurement is not VIOLATED"
    if expected_status and status != expected_status:
        return None
    return None


def validate_comparison(payload: dict, expect_build: str | None = None) -> dict:
    """Validate a comparison payload.

    Returns {"problems": [...], "blockers": [...], "decision": ..., "cases": {...}}.
    """
    problems: list[str] = []
    blockers: list[dict] = []
    cases_out: dict[str, str] = {}
    if not isinstance(payload, dict):
        return {
            "problems": ["comparison must be an object"],
            "blockers": [],
            "decision": "NO_TRUSTWORTHY_DECISION",
            "cases": {},
        }
    if payload.get("version") != COMPARISON_VERSION:
        problems.append(f"comparison version must be {COMPARISON_VERSION}")
    rule = payload.get("rule")
    if not isinstance(rule, dict):
        problems.append("comparison rule is missing")
        required: list[str] = []
    else:
        try:
            required = required_case_ids_from_rule(rule)
        except ValueError as exc:
            problems.append(f"invalid comparison rule: {exc}")
            required = []
    required_ids = payload.get("required_case_ids")
    if not isinstance(required_ids, list) or not required_ids:
        problems.append("required_case_ids is missing or empty")
        required_ids = []
    if len(set(required_ids)) != len(required_ids):
        problems.append("required_case_ids contains duplicates")
    if required and set(required_ids) != set(required):
        missing = sorted(set(required) - set(required_ids))
        extra = sorted(set(required_ids) - set(required))
        if missing:
            problems.append(f"required cases missing: {', '.join(missing)}")
        if extra:
            problems.append(f"unexpected required cases: {', '.join(extra)}")

    candidate = payload.get("candidate_build")
    reference = payload.get("reference_build")
    for label, build in (("candidate_build", candidate), ("reference_build", reference)):
        if not isinstance(build, dict):
            problems.append(f"{label} is missing")
            continue
        if not str(build.get("id") or "").strip():
            problems.append(f"{label}.id is missing")
        if not str(build.get("target_url") or "").strip():
            problems.append(f"{label}.target_url is missing")
    if isinstance(candidate, dict) and isinstance(reference, dict):
        if candidate.get("id") and candidate.get("id") == reference.get("id"):
            problems.append("candidate_build and reference_build must differ")
        if expect_build and candidate.get("id") != expect_build:
            problems.append(
                f"candidate build mismatch: {candidate.get('id')!r} expected {expect_build!r}"
            )
    if not isinstance(payload.get("environment"), dict) or not payload["environment"]:
        problems.append("comparison environment is missing")

    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases:
        problems.append("comparison cases are missing or empty")
        cases = []
    seen_cases = set()
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            problems.append(f"case {index} is not an object")
            continue
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id:
            problems.append(f"case {index} has no case_id")
            continue
        if case_id in seen_cases:
            problems.append(f"duplicate case: {case_id}")
            continue
        seen_cases.add(case_id)
        if required_ids and case_id not in required_ids:
            problems.append(f"unexpected case: {case_id}")
        test_hash = case.get("test_sha256")
        if not isinstance(test_hash, str) or not HEX64.match(test_hash):
            problems.append(f"case {case_id} has missing or invalid test_sha256")
        evidence_ids = case.get("evidence_ids")
        if not isinstance(evidence_ids, list) or not evidence_ids or not all(
            isinstance(item, str) and item for item in evidence_ids
        ):
            problems.append(f"case {case_id} has missing evidence_ids")
        attempts = case.get("attempts")
        if not isinstance(attempts, dict):
            problems.append(f"case {case_id} attempts missing")
            continue
        cand_attempts = attempts.get("candidate")
        ref_attempts = attempts.get("reference")
        for label, values in (("candidate", cand_attempts), ("reference", ref_attempts)):
            if not isinstance(values, list) or len(values) != 2:
                problems.append(
                    f"case {case_id} requires exactly two {label} attempts"
                )
        if not isinstance(cand_attempts, list) or not isinstance(ref_attempts, list):
            continue
        attempt_errors = []
        for label, values in (("candidate", cand_attempts), ("reference", ref_attempts)):
            for attempt in values:
                error = _attempt_valid(attempt)
                if error:
                    attempt_errors.append(f"{case_id} {label}: {error}")
        if attempt_errors:
            problems.extend(attempt_errors)
            continue
        c_statuses = [attempt["status"] for attempt in cand_attempts]
        r_statuses = [attempt["status"] for attempt in ref_attempts]
        if c_statuses == ["passed", "passed"] and r_statuses == ["passed", "passed"]:
            cases_out[case_id] = "PASS"
        elif c_statuses == ["assertion_failed", "assertion_failed"] and r_statuses == [
            "passed",
            "passed",
        ]:
            cases_out[case_id] = "DEFECT"
            blockers.append(
                {
                    "case_id": case_id,
                    "title": f"Required case {case_id} failed on candidate build",
                    "expected": case.get("expected"),
                    "candidate_actuals": [
                        attempt.get("measurement", {}).get("actual")
                        for attempt in cand_attempts
                    ],
                }
            )
        elif c_statuses == ["passed", "passed"] and r_statuses == [
            "assertion_failed",
            "assertion_failed",
        ]:
            cases_out[case_id] = "FIX_VERIFIED"
        else:
            problems.append(f"case {case_id} has inconclusive or mixed attempts")

    missing_cases = sorted(set(required_ids) - seen_cases) if required_ids else []
    if missing_cases:
        problems.append(f"required case results missing: {', '.join(missing_cases)}")

    if problems:
        decision = "NO_TRUSTWORTHY_DECISION"
    elif blockers:
        decision = "BLOCK"
    elif any(value == "FIX_VERIFIED" for value in cases_out.values()):
        decision = "FIX_VERIFIED"
    else:
        decision = "CLEAN"
    return {
        "problems": problems,
        "blockers": blockers,
        "decision": decision,
        "cases": cases_out,
    }


def build_comparison_payload(
    *,
    rule: dict,
    candidate_build: dict,
    reference_build: dict,
    environment: dict,
    case_results: list[dict],
    parent_comparison_id: str | None = None,
) -> dict:
    payload = {
        "version": COMPARISON_VERSION,
        "rule": rule,
        "candidate_build": candidate_build,
        "reference_build": reference_build,
        "environment": environment,
        "required_case_ids": required_case_ids_from_rule(rule),
        "cases": case_results,
    }
    if parent_comparison_id:
        payload["parent_comparison_id"] = parent_comparison_id
    validation = validate_comparison(payload)
    payload["decision"] = validation["decision"]
    return payload
