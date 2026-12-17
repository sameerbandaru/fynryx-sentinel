"""Run state advancement: verification dispatch, finalization, terminal reports.

The dispatcher moves a QUEUED run to RUNNING and enqueues agent roles; this
module observes finished agent executions and verification attempts and drives
the remaining legal transitions, generating the immutable report snapshot.
"""

from finalizer import finalize_run
from fynryx_contracts import RunState
from sqlalchemy import text
from state_machine import ALLOWED, TERMINAL, transition
from verify_dispatch import enqueue_verification

_TERMINAL = {state.value for state in TERMINAL}


def _record_transition(db, run_id, from_state, to_state, reason, actor):
    db.execute(
        text(
            """insert into run_transitions (id, run_id, from_state, to_state, reason, actor)
               values (gen_random_uuid(), :r, :f, :t, :reason, :a)"""
        ),
        {
            "r": run_id,
            "f": from_state.value if hasattr(from_state, "value") else str(from_state),
            "t": to_state.value if hasattr(to_state, "value") else str(to_state),
            "reason": reason,
            "a": actor,
        },
    )


def _transition_run(db, row, target, reason, actor="orchestrator"):
    current = RunState(row.state)
    if current in TERMINAL or target not in ALLOWED.get(current, frozenset()):
        return False
    transition(current, target)
    sql = "update runs set state=:t"
    if target in TERMINAL:
        sql += ", finished_at=now()"
    sql += " where id=:id and state=:f"
    params = {"t": target.value, "id": row.id, "f": current.value}
    if row.attempt_id is not None:
        sql += " and attempt_id=:a"
        params["a"] = row.attempt_id
    if db.execute(text(sql), params).rowcount != 1:
        return False
    _record_transition(db, row.id, current, target, reason, actor)
    return True


def _row(db, run_id):
    return db.execute(
        text(
            """select id, state, attempt_id from runs where id=:id"""
        ),
        {"id": run_id},
    ).first()


def _agent_states(db, run_id):
    return [
        row.state
        for row in db.execute(
            text("select state from agent_executions where run_id=:id"),
            {"id": run_id},
        ).fetchall()
    ]


def _pending_verifications(db, run_id):
    return db.execute(
        text(
            """select count(*) from findings f
               where f.run_id=:r
                 and (select count(*) from verification_attempts v
                      where v.finding_id=f.id) < 2"""
        ),
        {"r": run_id},
    ).scalar() or 0


def _advance_running(db, row, enqueue_job):
    states = _agent_states(db, row.id)
    if not states or any(state not in ("COMPLETED", "FAILED") for state in states):
        return False
    if any(state == "FAILED" for state in states):
        return _transition_run(db, row, RunState.FAILED, "agent failed")

    if not _transition_run(db, row, RunState.VERIFYING, "agents completed"):
        return False
    verifying = _row(db, row.id)
    enqueue_verification(db, enqueue_job, row.id)
    if _pending_verifications(db, row.id) == 0:
        return _finalize(db, verifying)
    return True


def _advance_verifying(db, row, enqueue_job):
    pending = _pending_verifications(db, row.id)
    if pending == 0:
        return _finalize(db, row)
    enqueue_verification(db, enqueue_job, row.id)
    return False


def _finalize(db, row):
    """Drive a VERIFYING run through FINALIZING to COMPLETED and snapshot it."""
    if not _transition_run(db, row, RunState.FINALIZING, "verification complete"):
        return False
    finalizing = _row(db, row.id)
    _transition_run(db, finalizing, RunState.COMPLETED, "report finalized")
    finalize_run(db, row.id)
    return True


def advance_runs(db, enqueue_job, actor="orchestrator") -> int:
    """Advance all active runs one step; finalize any terminal run without a report."""
    rows = db.execute(
        text(
            """select id, state, attempt_id from runs
               where state in ('RUNNING','VERIFYING','FINALIZING')"""
        )
    ).fetchall()
    advanced = 0
    for row in rows:
        state = RunState(row.state)
        if state is RunState.RUNNING:
            changed = _advance_running(db, row, enqueue_job)
        elif state is RunState.VERIFYING:
            changed = _advance_verifying(db, row, enqueue_job)
        elif state is RunState.FINALIZING:
            _transition_run(db, row, RunState.COMPLETED, "report finalized", actor)
            finalize_run(db, row.id)
            changed = True
        else:
            changed = False
        if changed:
            advanced += 1

    terminal_without_report = db.execute(
        text(
            """select id from runs r
               where r.state = any(:terminal)
                 and not exists (
                   select 1 from run_reports rep
                   where rep.run_id=r.id and rep.version=1
                 )"""
        ),
        {"terminal": list(_TERMINAL)},
    ).fetchall()
    for row in terminal_without_report:
        finalize_run(db, row.id)
    return advanced
