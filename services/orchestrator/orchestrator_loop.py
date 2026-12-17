"""Production orchestrator loop.

Publishes outbox events to Redis, consumes them exactly once, dispatches
queued runs to agent jobs, supervises active runs, and advances runs through
verification and finalization.
"""

import json
import os
import time

import redis
from advance import advance_runs
from consumer import consume
from db.session import SessionLocal
from dispatcher import dispatch_once
from recovery import recover_expired
from sentinel_runtime.logging import log_event
from sentinel_runtime.outbox import publish_pending
from supervisor import supervise_once

EVENTS = "sentinel:events"
QUEUE = "sentinel:jobs"


def publish(client, event):
    client.rpush(EVENTS, json.dumps(event, default=str))


def enqueue_job(client, job):
    client.rpush(QUEUE, json.dumps(job, default=str))


def _handle_event(db, event, client):
    def handler(ev):
        if ev.get("type") == "run.created":
            dispatch_once(db, lambda job: enqueue_job(client, job))

    return consume(db, event, handler)


def run_once(db, client) -> bool:
    """One orchestrator tick. Returns True when work was processed."""
    published = publish_pending(db, lambda event: publish(client, event))
    raw = client.lpop(EVENTS)
    processed = False
    if raw is not None:
        _handle_event(db, json.loads(raw), client)
        processed = True
    supervise_once(db)
    recover_expired(db, lambda job: enqueue_job(client, job))
    advance_runs(db, lambda job: enqueue_job(client, job))
    db.commit()
    return processed or bool(published)


def main() -> None:
    client = redis.Redis.from_url(
        os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True,
    )
    log_event("orchestrator.started")
    try:
        while True:
            with SessionLocal() as db:
                active = run_once(db, client)
            if not active:
                time.sleep(0.5)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
