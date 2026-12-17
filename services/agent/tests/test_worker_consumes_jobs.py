"""Worker consumes real dispatched jobs from Redis and handles redelivery."""

import json
import os

import redis
from agent_helpers import ScriptedProvider
from agent_worker import (
    PROCESSING,
    QUEUE,
    _requeue_processing,
    consume_job,
)
from browser.fake_engine import FakeBrowserEngine
from dispatcher import dispatch_once


class MemoryStore:
    def __init__(self):
        self.objects = {}

    def put(self, key, data, content_type):
        self.objects[key] = data
        return "digest"

    def get(self, key):
        return self.objects[key]


def _redis():
    client = redis.Redis.from_url(
        os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True,
    )
    client.delete(QUEUE, PROCESSING)
    return client


def _seed_queued_run(db):
    policy = json.dumps(
        {
            "authorized_domains": ["demo-booking"],
            "mode": "SAFE_TEST",
            "budget": {"limit_units": 1000},
            "redaction_policy_version": "v1",
            "policy_epoch": 1,
        }
    )
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'agent') returning id"
    )
    run_id = db.scalar(
        """insert into runs
           (id, project_id, target_url, objective, state, policy_snapshot,
            budget_limit_units)
           values (gen_random_uuid(), :p, 'http://demo-booking/search', 'test',
                   'QUEUED', cast(:pol as jsonb), 1000)
           returning id""",
        {"p": project_id, "pol": policy},
    )
    db.execute(
        """insert into daily_spend (spend_date, spent_units, reserved_units, limit_units)
           values (current_date, 0, 0, 2000)
           on conflict (spend_date) do update
           set spent_units=0, reserved_units=0, limit_units=2000"""
    )
    db.commit()
    return run_id


def _engine():
    return FakeBrowserEngine({"/search": {"page": "search"}})


def test_worker_consumes_dispatched_job_and_acks(db):
    client = _redis()
    run_id = _seed_queued_run(db)
    dispatch_once(db, lambda job: client.rpush(QUEUE, json.dumps(job)))
    db.commit()
    assert client.llen(QUEUE) == 2

    raw_explorer = client.lindex(QUEUE, 0)
    provider = ScriptedProvider(
        {
            "EXPLORER": [
                ("navigate", {"url": "http://demo-booking/search"}),
                ("finish", {"summary": "ok"}),
            ]
        }
    )
    assert consume_job(client, _engine(), provider, MemoryStore()) is True

    state = db.scalar(
        """select state from agent_executions
           where run_id=:r and role='EXPLORER'""",
        {"r": run_id},
    )
    assert state == "COMPLETED"
    assert (
        db.scalar(
            "select count(*) from journeys where run_id=:r", {"r": run_id}
        )
        == 1
    )
    assert client.llen(PROCESSING) == 0
    assert client.llen(QUEUE) == 1

    # Duplicate delivery of the finished job does not run the role again.
    calls_before = provider.calls
    client.lpush(QUEUE, raw_explorer)
    assert consume_job(client, _engine(), provider, MemoryStore()) is True
    assert provider.calls == calls_before
    assert (
        db.scalar(
            "select count(*) from journeys where run_id=:r", {"r": run_id}
        )
        == 1
    )
    assert client.llen(PROCESSING) == 0


def test_crash_before_ack_leaves_job_recoverable(db):
    client = _redis()
    run_id = _seed_queued_run(db)
    dispatch_once(db, lambda job: client.rpush(QUEUE, json.dumps(job)))
    db.commit()

    # Worker moves the job to processing and crashes before acknowledging.
    client.blmove(QUEUE, PROCESSING, timeout=1, src="LEFT", dest="RIGHT")
    assert client.llen(PROCESSING) == 1
    assert client.llen(QUEUE) == 1

    _requeue_processing(client)
    assert client.llen(PROCESSING) == 0
    assert client.llen(QUEUE) == 2

    provider = ScriptedProvider(
        {
            "EXPLORER": [
                ("navigate", {"url": "http://demo-booking/search"}),
                ("finish", {"summary": "ok"}),
            ]
        }
    )
    assert consume_job(client, _engine(), provider, MemoryStore()) is True
    assert (
        db.scalar(
            """select state from agent_executions
               where run_id=:r and role='EXPLORER'""",
            {"r": run_id},
        )
        == "COMPLETED"
    )
    assert client.llen(PROCESSING) == 0
