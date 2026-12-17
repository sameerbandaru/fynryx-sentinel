"""Recovery sweep for runs whose worker lease expired mid-flight."""

from sentinel_runtime.leases import reclaim_expired
from sqlalchemy import text


def recover_expired(db, enqueue_job, worker_id: str = "recovery") -> int:
    """Reclaim expired leases and re-enqueue unfinished agent executions.

    Called by the orchestrator loop so a crash after claim/inference never
    leaves a run permanently stranded. Jobs are re-enqueued under the new
    attempt_id; any delivery carrying the old attempt is rejected as stale.
    """
    reclaimed = reclaim_expired(db, worker_id)
    requeued = 0
    for lease in reclaimed:
        rows = db.execute(
            text(
                """update agent_executions
                   set attempt_id=:a, state='PENDING', heartbeat_at=null
                   where run_id=:r and state in ('PENDING','RUNNING')
                   returning role"""
            ),
            {"a": lease.attempt_id, "r": lease.run_id},
        ).fetchall()
        for row in rows:
            enqueue_job(
                {
                    "run_id": str(lease.run_id),
                    "role": row.role,
                    "attempt_id": str(lease.attempt_id),
                    "kind": "AGENT",
                    "payload": {},
                }
            )
            requeued += 1
    return requeued
