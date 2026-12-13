from dataclasses import dataclass

from sqlalchemy import text


class StaleWorkerError(RuntimeError):
    pass


@dataclass(frozen=True)
class Lease:
    run_id: str
    worker_id: str
    attempt_id: str
    lease_expires_at: object


def claim(session, run_id, worker_id):
    row = session.execute(
        text(
            """
            update runs set owner_worker=:w, attempt_id=gen_random_uuid(),
                   lease_expires_at=now() + interval '60 seconds'
            where id=:id and (lease_expires_at is null or lease_expires_at < now())
            returning id, owner_worker, attempt_id, lease_expires_at
            """
        ),
        {"w": worker_id, "id": run_id},
    ).first()
    if row is None:
        raise StaleWorkerError(f"run {run_id} is leased")
    return Lease(*row)


def heartbeat(session, lease):
    n = session.execute(
        text(
            """
            update runs set lease_expires_at=now() + interval '60 seconds'
            where id=:id and attempt_id=:a
            """
        ),
        {"id": lease.run_id, "a": lease.attempt_id},
    ).rowcount
    if n != 1:
        raise StaleWorkerError("lease lost")


def reclaim_expired(session, worker_id):
    rows = session.execute(
        text(
            """
            update runs set owner_worker=:w, attempt_id=gen_random_uuid(),
                   lease_expires_at=now() + interval '60 seconds'
            where lease_expires_at < now()
              and state not in ('COMPLETED','FAILED','CANCELLED','TIMED_OUT','BUDGET_EXCEEDED')
            returning id, owner_worker, attempt_id, lease_expires_at
            """
        ),
        {"w": worker_id},
    ).fetchall()
    return [Lease(*r) for r in rows]


def guarded_write(session, lease, sql, params):
    n = session.execute(
        text(sql + " and attempt_id=:__a"),
        {**params, "__a": lease.attempt_id},
    ).rowcount
    if n == 0:
        raise StaleWorkerError("write rejected: stale attempt")
    return n
