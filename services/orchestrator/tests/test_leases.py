import pytest

from leases import StaleWorkerError, claim, guarded_write, reclaim_expired


def test_claim_sets_attempt_and_lease(db, run_id):
    lease = claim(db, run_id, "w1")
    assert lease.attempt_id and lease.lease_expires_at


def test_stale_attempt_cannot_write(db, run_id):
    lease = claim(db, run_id, "w1")
    db.execute(
        "update runs set lease_expires_at = now() - interval '1 second' where id=:id",
        {"id": run_id},
    )
    new = reclaim_expired(db, "w2")[0]
    with pytest.raises(StaleWorkerError):
        guarded_write(
            db,
            lease,
            "update runs set state='RUNNING' where id=:id",
            {"id": run_id},
        )
    assert (
        guarded_write(
            db,
            new,
            "update runs set state='RUNNING' where id=:id",
            {"id": run_id},
        )
        == 1
    )
