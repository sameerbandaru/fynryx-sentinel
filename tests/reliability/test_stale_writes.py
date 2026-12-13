import pytest

from leases import StaleWorkerError, claim, guarded_write, reclaim_expired


def test_stale_attempt_cannot_publish(db, run_id):
    old = claim(db, run_id, "worker-old")
    db.execute(
        "update runs set lease_expires_at=now()-interval '1 second' where id=:i",
        {"i": run_id},
    )
    new = reclaim_expired(db, "worker-new")[0]
    with pytest.raises(StaleWorkerError):
        guarded_write(
            db, old, "update runs set state='VERIFYING' where id=:i", {"i": run_id}
        )
    assert (
        guarded_write(
            db, new, "update runs set state='VERIFYING' where id=:i", {"i": run_id}
        )
        == 1
    )
