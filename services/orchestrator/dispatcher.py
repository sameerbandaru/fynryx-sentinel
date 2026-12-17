"""Durable dispatcher: claim a queued run and enqueue agent jobs exactly once."""

from fynryx_contracts import RunState
from sentinel_runtime.leases import StaleWorkerError, claim
from sqlalchemy import text
from state_machine import transition


def _record_transition(db, run_id, from_state, to_state, actor):
    db.execute(
        text(
            """insert into run_transitions (id, run_id, from_state, to_state, reason, actor)
               values (gen_random_uuid(), :r, :f, :t, :reason, :a)"""
        ),
        {
            "r": run_id,
            "f": from_state.value if hasattr(from_state, "value") else str(from_state),
            "t": to_state.value if hasattr(to_state, "value") else str(to_state),
            "reason": "dispatch",
            "a": actor,
        },
    )


def dispatch_once(db, enqueue_job, worker_id="dispatcher") -> int:
    """Claim the oldest queued run. Returns number of jobs enqueued (0 or 2)."""
    row = db.execute(
        text(
            """select id, state from runs where state='QUEUED'
               order by created_at limit 1"""
        )
    ).first()
    if row is None:
        return 0

    try:
        lease = claim(db, row.id, worker_id)
    except StaleWorkerError:
        return 0

    transition(RunState.QUEUED, RunState.RUNNING)
    db.execute(
        text(
            """update runs set state='RUNNING', started_at=coalesce(started_at, now())
               where id=:id and attempt_id=:a"""
        ),
        {"id": row.id, "a": lease.attempt_id},
    )
    _record_transition(db, row.id, RunState.QUEUED, RunState.RUNNING, worker_id)

    enqueued = 0
    for role, kind in (("EXPLORER", "AGENT"), ("FUNCTIONAL", "AGENT")):
        db.execute(
            text(
                """insert into agent_executions
                   (id, run_id, role, state, attempt_id, usage)
                   values (gen_random_uuid(), :r, :role, 'PENDING', :a, '{}'::jsonb)"""
            ),
            {"r": row.id, "role": role, "a": lease.attempt_id},
        )
        enqueue_job(
            {
                "run_id": str(row.id),
                "role": role,
                "attempt_id": str(lease.attempt_id),
                "kind": kind,
                "payload": {},
            }
        )
        enqueued += 1
    return enqueued
