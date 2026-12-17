"""Crash-window durability: no run may remain permanently stranded."""

import json

import pytest
from advance import advance_runs
from agent_worker import handle_job
from browser.fake_engine import FakeBrowserEngine
from dispatcher import dispatch_once
from fynryx_contracts import (
    FindingCandidate,
    FindingCategory,
    InferenceResponse,
    InferenceUsage,
    ObservableAssertion,
    ProviderCapabilities,
)
from recovery import recover_expired
from runtime.findings import emit_candidate
from sentinel_runtime.leases import StaleWorkerError


class ScriptedProvider:
    def __init__(self, scripts):
        self._scripts = {role: list(steps) for role, steps in scripts.items()}
        self.calls = 0

    def capabilities(self):
        return ProviderCapabilities(
            tool_calling=True, structured_output=True, vision=False, max_context=128000
        )

    def model_for(self, role):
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
                {"function": {"name": tool, "arguments": json.dumps(params)}}
            ],
            usage=InferenceUsage(input_tokens=1, output_tokens=1),
        )

    def estimate_max_cost(self, request):
        return 100

    def price_usage(self, usage):
        return usage.input_tokens + usage.output_tokens


class MemoryStore:
    def __init__(self):
        self.objects = {}

    def put(self, key, data, content_type):
        self.objects[key] = data
        return "digest"

    def get(self, key):
        return self.objects[key]


def _seed_run(db, run_factory):
    run_id = run_factory(state="QUEUED", budget_limit_units=1000)
    policy = {
        "authorized_domains": ["demo-booking"],
        "mode": "SAFE_TEST",
        "budget": {"limit_units": 1000},
        "redaction_policy_version": "v1",
        "policy_epoch": 1,
    }
    db.execute(
        "update runs set policy_snapshot=cast(:p as jsonb) where id=:i",
        {"p": json.dumps(policy), "i": run_id},
    )
    db.commit()
    return run_id


def _expire_lease(db, run_id):
    db.execute(
        "update runs set lease_expires_at=now() - interval '1 second' where id=:i",
        {"i": run_id},
    )


def test_lease_expiry_requeues_unfinished_roles_and_rejects_stale_jobs(
    db, run_factory, daily_spend
):
    jobs = []
    run_id = _seed_run(db, run_factory)
    dispatch_once(db, jobs.append)
    db.commit()
    assert len(jobs) == 2

    # Crash after claim, before ack: lease expires.
    _expire_lease(db, run_id)
    requeued = []
    assert recover_expired(db, requeued.append) == 2
    db.commit()
    assert len(requeued) == 2
    new_attempt = str(
        db.scalar("select attempt_id from runs where id=:i", {"i": run_id})
    )
    assert all(job["attempt_id"] == new_attempt for job in requeued)
    assert {job["role"] for job in requeued} == {"EXPLORER", "FUNCTIONAL"}

    engine = FakeBrowserEngine({"/search": {"page": "search"}})
    # Delivery carrying the old attempt is rejected.
    stale_provider = ScriptedProvider({"EXPLORER": []})
    with pytest.raises(StaleWorkerError):
        handle_job(db, jobs[0], engine, stale_provider)
    db.rollback()
    assert stale_provider.calls == 0

    provider = ScriptedProvider(
        {
            "EXPLORER": [
                ("navigate", {"url": "http://demo-booking/search"}),
                ("finish", {"summary": "ok"}),
            ],
            "FUNCTIONAL": [
                ("navigate", {"url": "http://demo-booking/search"}),
                ("finish", {"summary": "ok"}),
            ],
        }
    )
    for job in requeued:
        handle_job(db, job, engine, provider, MemoryStore())
    states = [
        row.state
        for row in db.execute(
            "select state from agent_executions where run_id=:r", {"r": run_id}
        ).fetchall()
    ]
    assert states == ["COMPLETED", "COMPLETED"]

    advance_runs(db, lambda job: None)
    db.commit()
    assert (
        db.scalar("select state from runs where id=:i", {"i": run_id})
        == "COMPLETED"
    )
    assert (
        db.scalar(
            "select count(*) from run_reports where run_id=:r", {"r": run_id}
        )
        == 1
    )


def test_crash_before_artifact_upload_recovers_evidence(db, run_factory, daily_spend):
    jobs = []
    run_id = _seed_run(db, run_factory)
    dispatch_once(db, jobs.append)
    db.commit()
    functional_job = next(job for job in jobs if job["role"] == "FUNCTIONAL")

    # Simulate the crash window: candidate persisted, artifacts never uploaded.
    assertion = ObservableAssertion(
        kind="TEXT_CONTAINS", target="#total", expected="360.00"
    )
    candidate = FindingCandidate(
        category=FindingCategory.FUNCTIONAL,
        title="Total is not recomputed after seat count changes",
        expected="total equals fare times seats",
        actual="total stayed at 120.00 after selecting 3 seats",
        assertion=assertion,
        trace=[],
        routes=["/checkout"],
        failure_signature="TEXT_CONTAINS:#total:360.00:120.00",
    )
    from runtime.fencing import lease_for_job

    lease = lease_for_job(db, functional_job, "agent-1")
    finding_id = emit_candidate(db, lease, candidate)
    db.execute(
        """update agent_executions set state='RUNNING'
           where run_id=:r and role='FUNCTIONAL'""",
        {"r": run_id},
    )
    db.commit()
    assert (
        db.scalar(
            "select count(*) from finding_evidence where finding_id=:f",
            {"f": finding_id},
        )
        == 0
    )

    _expire_lease(db, run_id)
    requeued = []
    assert recover_expired(db, requeued.append) == 2
    db.commit()

    provider = ScriptedProvider(
        {
            "EXPLORER": [
                ("navigate", {"url": "http://demo-booking/checkout"}),
                ("finish", {"summary": "ok"}),
            ],
            "FUNCTIONAL": [
                ("navigate", {"url": "http://demo-booking/checkout"}),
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
                ("finish", {"summary": "ok"}),
            ],
        }
    )
    engine = FakeBrowserEngine({"/checkout": {"total": "120.00"}})
    for job in requeued:
        handle_job(db, job, engine, provider, MemoryStore())

    assert (
        db.scalar(
            "select count(*) from findings where run_id=:r", {"r": run_id}
        )
        == 1
    )
    roles = {
        row.role
        for row in db.execute(
            "select role from finding_evidence where finding_id=:f",
            {"f": finding_id},
        ).fetchall()
    }
    assert roles == {"trace", "action_log"}

    verify_jobs = []
    advance_runs(db, verify_jobs.append)
    db.commit()
    assert (
        db.scalar("select state from runs where id=:i", {"i": run_id})
        == "VERIFYING"
    )
    assert len(verify_jobs) == 1 and verify_jobs[0]["kind"] == "VERIFY"


def test_finalizing_crash_is_completed_once(db, run_factory):
    run_id = run_factory(state="FINALIZING")
    db.commit()
    advance_runs(db, lambda job: None)
    db.commit()
    assert (
        db.scalar("select state from runs where id=:i", {"i": run_id})
        == "COMPLETED"
    )
    assert (
        db.scalar(
            "select count(*) from run_reports where run_id=:r", {"r": run_id}
        )
        == 1
    )

    # Re-running recovery/finalization is idempotent.
    advance_runs(db, lambda job: None)
    db.commit()
    assert (
        db.scalar(
            "select count(*) from run_reports where run_id=:r", {"r": run_id}
        )
        == 1
    )


def test_cancelled_run_is_finalized_with_partial_snapshot(db, run_factory):
    run_id = run_factory(state="CANCELLED")
    db.commit()
    advance_runs(db, lambda job: None)
    db.commit()
    snapshot = db.scalar(
        "select snapshot from run_reports where run_id=:r", {"r": run_id}
    )
    assert snapshot["state"] == "CANCELLED"
    assert snapshot["partial"] is True
