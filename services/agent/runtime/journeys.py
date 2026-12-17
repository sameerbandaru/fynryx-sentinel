import json
from types import SimpleNamespace

from sentinel_runtime.leases import StaleWorkerError
from sqlalchemy import text


def assert_lease(db, lease):
    current = db.scalar(
        text(
            """select 1 from runs
               where id=cast(:id as uuid) and attempt_id=cast(:a as uuid)"""
        ),
        {"id": lease.run_id, "a": lease.attempt_id},
    )
    if not current:
        raise StaleWorkerError("stale lease")


def publish_journey(db, lease, journey):
    assert_lease(db, lease)
    db.execute(
        text(
            """insert into journeys
               (id, run_id, discovered_by, steps, routes, status)
               values (gen_random_uuid(), :run, :by,
                       cast(:steps as jsonb), cast(:routes as jsonb), 'DISCOVERED')"""
        ),
        {
            "run": lease.run_id,
            "by": lease.worker_id,
            "steps": json.dumps([step.model_dump(mode="json") for step in journey.steps]),
            "routes": json.dumps(journey.routes),
        },
    )


def claim_journey(db, lease):
    assert_lease(db, lease)
    row = db.execute(
        text(
            """update journeys
               set status='CLAIMED', claimed_by=:w,
                   claim_expires_at=now() + interval '60 seconds'
               where id = (
                   select id from journeys
                   where run_id=:run
                     and (status='DISCOVERED'
                          or (status='CLAIMED' and claim_expires_at < now()))
                   order by id
                   limit 1
                   for update skip locked
               )
               returning id, steps, routes"""
        ),
        {"run": lease.run_id, "w": lease.worker_id},
    ).first()
    if row is None:
        return None
    return SimpleNamespace(id=row.id, steps=row.steps, routes=row.routes)
