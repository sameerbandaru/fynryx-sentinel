"""Deterministic operational vertical slice (P2-VS.1).

Uses the real database, Redis, MinIO, Playwright engine, and the real demo
application with a scripted (recorded) inference provider. It is not live
discovery and must not be presented as such.
"""

import json
import os

import redis
from advance import advance_runs
from agent_worker import handle_job
from artifacts.storage import MinioArtifactStore
from browser.engine import PlaywrightEngine
from consumer import consume
from dispatcher import dispatch_once
from fynryx_contracts import (
    InferenceResponse,
    InferenceUsage,
    ProviderCapabilities,
)
from sentinel_runtime.outbox import publish_pending
from verifier.worker import handle_verify_job

QUEUE = "sentinel:jobs"
EVENTS = "sentinel:events"
VERIFIER_TOKEN = "test-token"


class ScriptedProvider:
    """Recorded provider: returns the next scripted tool call per role."""

    def __init__(self, scripts):
        self._scripts = {role: list(steps) for role, steps in scripts.items()}
        self.calls = 0

    def capabilities(self):
        return ProviderCapabilities(
            tool_calling=True,
            structured_output=True,
            vision=False,
            max_context=128000,
        )

    def model_for(self, role: str) -> str:
        return f"scripted-{role}"

    def complete(self, request):
        self.calls += 1
        role = request.model.split("scripted-", 1)[-1]
        steps = self._scripts[role]
        if not steps:
            return InferenceResponse(
                content="{}", usage=InferenceUsage(input_tokens=1, output_tokens=1)
            )
        tool, params = steps.pop(0)
        return InferenceResponse(
            content="",
            tool_calls=[
                {
                    "function": {
                        "name": tool,
                        "arguments": json.dumps(params),
                    }
                }
            ],
            usage=InferenceUsage(input_tokens=1, output_tokens=1),
        )

    def estimate_max_cost(self, request) -> int:
        return 100

    def price_usage(self, usage: InferenceUsage) -> int:
        return usage.input_tokens + usage.output_tokens


def test_deterministic_vertical_slice(api_client, db, demo_server):
    # 1. Create a run via the API: outbox row commits atomically with the run.
    response = api_client.post(
        "/runs",
        json={
            "target_url": demo_server + "/checkout",
            "objective": "verify checkout total recomputes with seats",
            "approved_rules": [
                {
                    "id": "checkout-total-3-seats",
                    "kind": "TEXT_CONTAINS",
                    "target": "#total",
                    "expected": "360.00",
                    "source": "tests/e2e/test_vertical_slice.py",
                    "version": "1",
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    run = response.json()
    run_id = run["id"]
    assert run["state"] == "QUEUED"

    outbox = db.execute(
        "select id, event_type, payload from outbox where aggregate_id=:a",
        {"a": run_id},
    ).fetchall()
    assert len(outbox) == 1
    assert outbox[0].event_type == "run.created"

    client = redis.Redis.from_url(
        os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True,
    )
    client.delete(QUEUE, EVENTS)

    # 2. Orchestrator publishes the outbox event; dispatcher claims the run.
    published = publish_pending(
        db, lambda event: client.rpush(EVENTS, json.dumps(event, default=str))
    )
    db.commit()
    assert published == 1
    event = json.loads(client.lpop(EVENTS))

    def handle(ev):
        dispatch_once(db, lambda job: client.rpush(QUEUE, json.dumps(job, default=str)))

    assert consume(db, event, handle) is True
    assert consume(db, event, handle) is False  # duplicate delivery is ignored
    db.commit()

    run_state = db.scalar(
        "select state from runs where id=cast(:id as uuid)", {"id": run_id}
    )
    assert run_state == "RUNNING"
    executions = db.execute(
        """select role, state from agent_executions
           where run_id=cast(:id as uuid) order by role""",
        {"id": run_id},
    ).fetchall()
    assert [(row.role, row.state) for row in executions] == [
        ("EXPLORER", "PENDING"),
        ("FUNCTIONAL", "PENDING"),
    ]

    queued = [json.loads(client.lpop(QUEUE)) for _ in range(2)]
    assert {job["role"] for job in queued} == {"EXPLORER", "FUNCTIONAL"}

    # 3. Agent worker consumes each job with the real Playwright engine.
    engine = PlaywrightEngine(
        reset_url=demo_server + "/__test__/reset", verifier_token=VERIFIER_TOKEN
    )
    store = MinioArtifactStore()
    provider = ScriptedProvider(
        {
            "EXPLORER": [
                ("navigate", {"url": demo_server + "/search"}),
                ("snapshot", {}),
                ("finish", {"summary": "explored search"}),
            ],
            "FUNCTIONAL": [
                ("navigate", {"url": demo_server + "/checkout"}),
                ("select_option", {"ref": "Seats", "value": "3"}),
                (
                    "assert",
                    {
                        "assertion": {
                            "kind": "TEXT_CONTAINS",
                            "target": "#total",
                            "expected": "360.00",
                        },
                        "title": "Total is not recomputed after seat count changes",
                        "expected": "total equals fare times seats",
                        "actual": "total stayed at 120.00 after selecting 3 seats",
                    },
                ),
                ("finish", {"summary": "checked total"}),
            ],
        }
    )
    for job in queued:
        handle_job(db, job, engine, provider, store)

    executions = db.execute(
        """select role, state from agent_executions
           where run_id=cast(:id as uuid) order by role""",
        {"id": run_id},
    ).fetchall()
    assert [(row.role, row.state) for row in executions] == [
        ("EXPLORER", "COMPLETED"),
        ("FUNCTIONAL", "COMPLETED"),
    ]
    assert (
        db.scalar(
            "select count(*) from journeys where run_id=cast(:id as uuid)",
            {"id": run_id},
        )
        == 1
    )

    findings = db.execute(
        """select id, assertion, verification_status, evidence_completeness,
                  release_eligible
           from findings where run_id=cast(:id as uuid)""",
        {"id": run_id},
    ).fetchall()
    assert len(findings) == 1
    finding = findings[0]
    finding_id = finding.id
    assert finding.assertion["kind"] == "TEXT_CONTAINS"
    assert finding.assertion["target"] == "#total"
    assert finding.assertion["expected"] == "360.00"

    roles = {
        row.role
        for row in db.execute(
            "select role from finding_evidence where finding_id=:f",
            {"f": finding_id},
        ).fetchall()
    }
    assert roles == {"trace", "action_log", "screenshot"}

    # 4. Advance to VERIFYING; the verifier runs exactly two isolated attempts.
    verify_jobs = []
    advance_runs(db, verify_jobs.append)
    db.commit()
    assert len(verify_jobs) == 1
    assert verify_jobs[0]["kind"] == "VERIFY"
    assert (
        db.scalar("select state from runs where id=cast(:id as uuid)", {"id": run_id})
        == "VERIFYING"
    )

    status = handle_verify_job(db, verify_jobs[0], engine, store)
    assert status.value == "CONFIRMED"

    attempts = db.execute(
        """select attempt_no, outcome from verification_attempts
           where finding_id=:f order by attempt_no""",
        {"f": finding_id},
    ).fetchall()
    assert [(a.attempt_no, a.outcome) for a in attempts] == [
        (1, "REPRODUCED"),
        (2, "REPRODUCED"),
    ]
    finding = db.execute(
        """select verification_status, evidence_completeness, release_eligible
           from findings where id=:id""",
        {"id": finding_id},
    ).first()
    assert finding.verification_status == "CONFIRMED"
    assert finding.evidence_completeness == "COMPLETE"
    assert finding.release_eligible is True

    # 5. Finalization writes one immutable report snapshot and completes the run.
    advance_runs(db, lambda job: None)
    db.commit()
    assert (
        db.scalar("select state from runs where id=cast(:id as uuid)", {"id": run_id})
        == "COMPLETED"
    )
    reports = db.execute(
        "select version, snapshot from run_reports where run_id=cast(:id as uuid)",
        {"id": run_id},
    ).fetchall()
    assert len(reports) == 1
    assert reports[0].version == 1
    assert reports[0].snapshot["state"] == "COMPLETED"
    assert reports[0].snapshot["findings"][0]["id"] == str(finding_id)

    # 6. The live API exposes run progress, finding status, and evidence.
    progress = api_client.get(f"/runs/{run_id}/progress").json()
    assert progress["state"] == "COMPLETED"
    assert progress["journeys_count"] == 1
    assert progress["candidates_count"] == 1
    assert progress["confirmed_count"] == 1

    listed = api_client.get(f"/runs/{run_id}/findings").json()
    assert len(listed) == 1
    assert listed[0]["verification_status"] == "CONFIRMED"
    assert listed[0]["evidence_completeness"] == "COMPLETE"

    artifact_id = db.scalar(
        "select artifact_id from finding_evidence where finding_id=:f and role='screenshot'",
        {"f": finding_id},
    )
    url_response = api_client.get(f"/artifacts/{artifact_id}/url")
    assert url_response.status_code == 200
    assert "Signature=" in url_response.json()["url"]

    engine.close()
