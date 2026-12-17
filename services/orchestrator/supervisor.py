"""Run supervisor: enforce timeout, budget, cancellation, and revocation."""

from datetime import UTC, timedelta

from fynryx_contracts import RunState, TerminationReason
from sqlalchemy import text
from state_machine import ALLOWED, TERMINAL, transition


def _terminate(db, row, target: RunState, reason: TerminationReason, actor="supervisor"):
    current = RunState(row.state)
    if current in TERMINAL or target not in ALLOWED.get(current, frozenset()):
        return None
    transition(current, target)
    db.execute(
        text(
            """update runs set state=:s, termination_reason=:r, finished_at=now()
               where id=:id"""
        ),
        {"s": target.value, "r": reason.value, "id": row.id},
    )
    db.execute(
        text(
            """insert into run_transitions (id, run_id, from_state, to_state, reason, actor)
               values (gen_random_uuid(), :r, :f, :t, :reason, :a)"""
        ),
        {
            "r": row.id,
            "f": current.value,
            "t": target.value,
            "reason": reason.value,
            "a": actor,
        },
    )
    return target


def supervise_once(db, max_run_seconds=900) -> int:
    """Terminate expired/cancelled/exhausted active runs. Returns reasons applied."""
    rows = db.execute(
        text(
            """select r.id, r.state, r.cancel_requested, r.started_at,
                      r.budget_limit_units, r.budget_spent_units, r.budget_reserved_units,
                      t.revoked_at as target_revoked
               from runs r
               left join authorized_targets t on t.id = r.authorized_target_id
               where r.state in ('QUEUED','RUNNING','VERIFYING','FINALIZING')"""
        )
    ).fetchall()

    applied = 0
    for row in rows:
        result = None
        if row.target_revoked is not None:
            result = _terminate(db, row, RunState.CANCELLED, TerminationReason.AUTHORIZATION_REVOKED)
        elif row.cancel_requested:
            result = _terminate(db, row, RunState.CANCELLED, TerminationReason.USER_CANCELLED)
        elif row.started_at is not None and _is_expired(row.started_at, max_run_seconds):
            result = _terminate(db, row, RunState.TIMED_OUT, TerminationReason.TIMED_OUT)
        elif (
            row.budget_limit_units
            and row.budget_spent_units + row.budget_reserved_units >= row.budget_limit_units
        ):
            result = _terminate(db, row, RunState.BUDGET_EXCEEDED, TerminationReason.BUDGET_EXCEEDED)
        if result is not None:
            applied += 1
    return applied


def _is_expired(started_at, max_run_seconds: int) -> bool:
    from datetime import datetime

    now = datetime.now(UTC)
    started = started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    return started + timedelta(seconds=max_run_seconds) <= now
