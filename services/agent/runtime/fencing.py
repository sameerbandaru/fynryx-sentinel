"""Fenced lease derived from a dispatched job.

The dispatcher owns the run lease and stamps its attempt_id on every queued
job. Workers resume that lease instead of claiming a second one, so all
writes stay fenced to the dispatched attempt.
"""

from sentinel_runtime.leases import Lease, StaleWorkerError
from sqlalchemy import text


def lease_for_job(db, job, worker_id) -> Lease:
    row = db.execute(
        text("select attempt_id from runs where id=:id"), {"id": job["run_id"]}
    ).first()
    if row is None or str(row.attempt_id) != str(job.get("attempt_id")):
        raise StaleWorkerError("job attempt is stale")
    return Lease(
        run_id=job["run_id"],
        worker_id=worker_id,
        attempt_id=row.attempt_id,
        lease_expires_at=None,
    )
