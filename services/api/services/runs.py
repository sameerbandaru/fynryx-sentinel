import fnmatch
import json
import os
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from sentinel_runtime.outbox import enqueue
from sqlalchemy import text

DEFAULT_BUDGET_UNITS = 200
REDACTION_POLICY_VERSION = "v1"


def default_budget() -> dict:
    try:
        limit = int(os.environ.get("RUN_BUDGET_UNITS", str(DEFAULT_BUDGET_UNITS)))
    except ValueError:
        limit = DEFAULT_BUDGET_UNITS
    return {"limit_units": max(1, limit)}


class AuthorizationError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


class AdmissionError(Exception):
    status = 429


def admit(db) -> None:
    daily_limit = int(os.environ.get("DAILY_BUDGET_UNITS", "2000"))
    spend = db.execute(
        text(
            "select spent_units + reserved_units from daily_spend where spend_date=current_date"
        )
    ).scalar() or 0
    if spend >= daily_limit:
        raise AdmissionError("daily inference budget exhausted")
    active = db.execute(
        text(
            """select count(*) from runs
               where state in ('QUEUED','RUNNING','VERIFYING','FINALIZING')"""
        )
    ).scalar() or 0
    if active >= int(os.environ.get("MAX_CONCURRENT_RUNS", "2")):
        raise AdmissionError("maximum concurrent runs reached")


def _default_project(db):
    project_id = db.execute(
        text("select id from projects order by created_at limit 1")
    ).scalar()
    if project_id is None:
        project_id = db.execute(
            text("insert into projects (id, name) values (gen_random_uuid(), 'default') returning id")
        ).scalar()
    return project_id


ALLOWED_MODES = {"OBSERVE", "SAFE_TEST", "SANDBOX"}
SUPPORTED_RULE_KINDS = {
    "TEXT_CONTAINS",
    "NUMERIC_EQUALS",
    "ELEMENT_PRESENT",
    "ELEMENT_ABSENT",
    "URL_PATH_EQUALS",
    "QUANTITY_UNIT_FARE",
}
MAX_QUANTITY_CASES = 4


def _decimal(value):
    try:
        return Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError):
        return None


def _validate_quantity_rule(rule: dict, target_url: str, target_pattern: str) -> None:
    required = ("id", "target_url", "route", "quantity_control", "result_target", "unit_fare")
    for key in required:
        if not isinstance(rule.get(key), str) or not rule[key].strip():
            raise AuthorizationError(f"quantity rule requires {key}", 422)
    fare = _decimal(rule["unit_fare"])
    if fare is None or fare <= 0:
        raise AuthorizationError("quantity rule unit_fare must be positive", 422)
    precision = rule.get("precision")
    if isinstance(precision, bool) or not isinstance(precision, int) or not 0 <= precision <= 4:
        raise AuthorizationError("quantity rule precision must be 0..4", 422)
    promotion = rule.get("promotion_condition", "none")
    if promotion not in {"none", "applied"}:
        raise AuthorizationError("quantity rule promotion_condition is invalid", 422)
    options = rule.get("options")
    if not isinstance(options, list) or not 1 <= len(options) <= MAX_QUANTITY_CASES:
        raise AuthorizationError("quantity rule options must contain 1 to 4 quantities", 422)
    max_cases = rule.get("max_cases", MAX_QUANTITY_CASES)
    if (
        isinstance(max_cases, bool)
        or not isinstance(max_cases, int)
        or not 1 <= max_cases <= MAX_QUANTITY_CASES
    ):
        raise AuthorizationError("quantity rule max_cases must be 1..4", 422)
    seen = set()
    for raw in options:
        quantity = _decimal(raw)
        if quantity is None or quantity <= 0 or quantity in seen:
            raise AuthorizationError("quantity rule options must be unique positive values", 422)
        seen.add(quantity)
    pattern = target_pattern.replace("%", "*")
    if not fnmatch.fnmatch(target_url, pattern):
        raise AuthorizationError("quantity rule target_url is not authorized", 422)
    if not isinstance(rule.get("target_url"), str) or not rule["target_url"]:
        raise AuthorizationError("quantity rule target_url is required", 422)
    if urlsplit(rule["target_url"]).path != rule["route"]:
        raise AuthorizationError("quantity rule route does not match target_url", 422)


def _validate_rules(approved_rules, target_url, target_pattern) -> None:
    if approved_rules is None:
        return
    if not isinstance(approved_rules, list):
        raise AuthorizationError("approved_rules must be a list", 422)
    quantity_rules = 0
    for rule in approved_rules:
        if not isinstance(rule, dict):
            raise AuthorizationError("approved rule must be an object", 422)
        kind = rule.get("kind")
        if kind not in SUPPORTED_RULE_KINDS:
            raise AuthorizationError("approved rule has unsupported kind", 422)
        if kind == "QUANTITY_UNIT_FARE":
            quantity_rules += 1
            _validate_quantity_rule(rule, target_url, target_pattern)
            continue
        if not isinstance(rule.get("target"), str) or not rule["target"].strip():
            raise AuthorizationError("approved rule requires target", 422)
        if not isinstance(rule.get("expected"), str) or not rule["expected"].strip():
            raise AuthorizationError("approved rule requires expected", 422)
    if quantity_rules > 1:
        raise AuthorizationError("at most one quantity rule is supported per run", 422)


def _validate_request(objective, mode, budget, approved_rules=None):
    if not isinstance(objective, str) or not objective.strip():
        raise AuthorizationError("objective is required", 422)
    if mode is not None and mode not in ALLOWED_MODES:
        raise AuthorizationError("invalid execution mode", 422)
    if budget is not None:
        if not isinstance(budget, dict):
            raise AuthorizationError("invalid budget", 422)
        limit = budget.get("limit_units")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise AuthorizationError("budget limit_units must be a positive integer", 422)
    if approved_rules is not None and not isinstance(approved_rules, list):
        raise AuthorizationError("approved_rules must be a list", 422)


def create_run(
    db,
    user_id,
    target_url,
    objective,
    mode=None,
    budget=None,
    approved_rules=None,
    project_id=None,
):
    _validate_request(objective, mode, budget, approved_rules)
    admit(db)
    target = db.execute(
        text(
            """select id, project_id, url_pattern, mode,
                      (active and revoked_at is null
                       and (expires_at is null or expires_at > now())) as valid
               from authorized_targets
               where :url like url_pattern
               order by approved_at desc nulls last
               limit 1"""
        ),
        {"url": target_url},
    ).first()
    if target is None:
        raise AuthorizationError("target is not authorized", 422)
    if not target.valid:
        raise AuthorizationError("target authorization expired or revoked", 403)
    if project_id is not None and str(target.project_id) != str(project_id):
        raise AuthorizationError("target is not authorized for this project", 403)
    _validate_rules(approved_rules, target_url, target.url_pattern)

    selected_budget = dict(budget or default_budget())
    if approved_rules:
        selected_budget["approved_rules"] = approved_rules
    snapshot = {
        "authorized_domains": [target.url_pattern],
        "mode": mode or target.mode,
        "budget": selected_budget,
        "redaction_policy_version": REDACTION_POLICY_VERSION,
        "policy_epoch": 1,
    }
    run = db.execute(
        text(
            """insert into runs
               (id, project_id, authorized_target_id, target_url, objective, state,
                policy_snapshot, policy_epoch, budget_limit_units)
               values (gen_random_uuid(), :p, :t, :u, :o, 'QUEUED',
                       cast(:s as jsonb), 1, :b)
               returning id, state, target_url, objective, policy_snapshot, created_at"""
        ),
        {
            "p": project_id or _default_project(db),
            "t": target.id,
            "u": target_url,
            "o": objective,
            "s": json.dumps(snapshot),
            "b": selected_budget["limit_units"],
        },
    ).first()
    enqueue(db, str(run.id), "run.created", {"run_id": str(run.id)})
    return run


def serialize_run(row):
    return {
        "id": str(row.id),
        "state": row.state,
        "policy_snapshot": row.policy_snapshot,
        "target_url": getattr(row, "target_url", None),
        "objective": getattr(row, "objective", None),
        "created_at": getattr(row, "created_at", None).isoformat()
        if getattr(row, "created_at", None)
        else None,
    }
