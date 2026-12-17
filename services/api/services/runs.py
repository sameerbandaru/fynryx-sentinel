import json
import os

from sentinel_runtime.outbox import enqueue
from sqlalchemy import text

DEFAULT_BUDGET = {"limit_units": 200}
REDACTION_POLICY_VERSION = "v1"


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


def create_run(db, user_id, target_url, objective, mode=None, budget=None):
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

    snapshot = {
        "authorized_domains": [target.url_pattern],
        "mode": mode or target.mode,
        "budget": budget or DEFAULT_BUDGET,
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
               returning id, state, policy_snapshot, created_at"""
        ),
        {
            "p": _default_project(db),
            "t": target.id,
            "u": target_url,
            "o": objective,
            "s": json.dumps(snapshot),
            "b": (budget or DEFAULT_BUDGET)["limit_units"],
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
        "created_at": getattr(row, "created_at", None).isoformat()
        if getattr(row, "created_at", None)
        else None,
    }
