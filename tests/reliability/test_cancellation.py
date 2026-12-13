from state_machine import TERMINAL, transition
from fynryx_contracts import RunState


def test_cancellation_flag_is_durable(db, run_id):
    db.execute("update runs set cancel_requested=true where id=:i", {"i": run_id})
    assert db.scalar("select cancel_requested from runs where id=:i", {"i": run_id}) is True


def test_cancelled_run_cannot_become_completed(db, run_id):
    db.execute("update runs set state='CANCELLED' where id=:i", {"i": run_id})
    assert RunState.CANCELLED in TERMINAL
    try:
        transition(RunState.CANCELLED, RunState.COMPLETED)
    except ValueError:
        pass
    else:
        raise AssertionError("terminal state transitioned")
