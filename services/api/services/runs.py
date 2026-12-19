import json
import os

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
}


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
    if approved_rules is not None:
        if not isinstance(approved_rules, list):
            raise AuthorizationError("approved_rules must be a list", 422)
        for rule in approved_rules:
            if not isinstance(rule, dict):
                raise AuthorizationError("approved rule must be an object", 422)
            if rule.get("kind") not in SUPPORTED_RULE_KINDS:
                raise AuthorizationError("approved rule has unsupported kind", 422)
            if not isinstance(rule.get("target"), str) or not rule["target"].strip():
                raise AuthorizationError("approved rule requires target", 422)
            if not isinstance(rule.get("expected"), str) or not rule["expected"].strip():
                raise AuthorizationError("approved rule requires expected", 422)


def create_run(
    db, user_id, target_url, objective, mode=None, budget=None, approved_rules=None
):
    _validate_request(objective, mode, budget, approved_rules)
    admit(db)
    target = db.execute(
        text(
            """select id, url_pattern, mode,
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
            "p": _default_project(db),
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
