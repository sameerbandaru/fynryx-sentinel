"""Production agent worker entrypoint.

Consumes dispatched jobs from Redis, builds a real AgentContext
(Playwright engine + configured inference provider), runs the assigned
role, and acknowledges durably. There is no silent fallback to fakes:
without a configured provider the worker exits with an error unless
ALLOW_FAKE_PROVIDER=1 is set explicitly (deterministic tests only).
"""

import json
import os
import time

import redis
from browser.engine import build_browser_engine
from db.session import SessionLocal
from fynryx_contracts import ExecutionMode, RunPolicySnapshot
from runtime.artifacts import persist_candidate_evidence
from runtime.context import AgentContext
from runtime.explorer import ExplorerAgent
from runtime.fencing import lease_for_job
from runtime.findings import emit_candidate
from runtime.functional import FunctionalAgent
from runtime.journeys import claim_journey, publish_journey
from sentinel_runtime.leases import StaleWorkerError, heartbeat
from sentinel_runtime.logging import log_event
from sqlalchemy import text
from verifier.worker import handle_verify_job

QUEUE = "sentinel:jobs"
PROCESSING = "sentinel:jobs:processing"


def build_provider():
    api_key = os.environ.get("INFERENCE_API_KEY")
    if api_key:
        from inference.openai_compatible import OpenAICompatibleProvider

        models = {
            "EXPLORER": os.environ.get("MODEL_EXPLORE", ""),
            "FUNCTIONAL": os.environ.get("MODEL_FUNCTIONAL", ""),
            "VERIFIER": os.environ.get("MODEL_VERIFY", ""),
        }
        pricing = {
            "input": int(os.environ.get("PRICE_INPUT_UNITS", "1")),
            "output": int(os.environ.get("PRICE_OUTPUT_UNITS", "1")),
        }
        return OpenAICompatibleProvider(
            base_url=os.environ.get("INFERENCE_BASE_URL", "https://api.openai.com/v1"),
            api_key=api_key,
            models=models,
            pricing=pricing,
        )
    if os.environ.get("ALLOW_FAKE_PROVIDER") == "1":
        log_event("worker.fake_provider_enabled")
        from inference.fake import FakeProvider

        return FakeProvider()
    raise SystemExit("INFERENCE_API_KEY is required (or ALLOW_FAKE_PROVIDER=1 for tests)")


def _open_store():
    from artifacts.storage import MinioArtifactStore

    return MinioArtifactStore()


def _set_execution_state(db, lease, role, state):
    db.execute(
        text(
            """update agent_executions set state=:s, heartbeat_at=now()
               where run_id=:r and role=:role and attempt_id=:a"""
        ),
        {"s": state, "r": lease.run_id, "role": role, "a": lease.attempt_id},
    )


def _execution_state(db, lease, role):
    return db.execute(
        text(
            """select state from agent_executions
               where run_id=:r and role=:role and attempt_id=:a"""
        ),
        {"r": lease.run_id, "role": role, "a": lease.attempt_id},
    ).scalar()


def handle_job(db, job, engine, provider, store=None):
    run_id = job["run_id"]
    role = job["role"]
    worker_id = os.environ.get("WORKER_ID", "agent-1")
    lease = lease_for_job(db, job, worker_id)
    if _execution_state(db, lease, role) in ("COMPLETED", "FAILED"):
        # Duplicate delivery of a finished execution must not run it again.
        return None
    heartbeat(db, lease)
    _set_execution_state(db, lease, role, "RUNNING")

    policy_row = db.execute(
        text("select policy_snapshot from runs where id=:id"), {"id": run_id}
    ).first()
    policy = RunPolicySnapshot(**policy_row.policy_snapshot)
    mode = ExecutionMode(policy.mode)
    model = provider.model_for(role) if hasattr(provider, "model_for") else "fake"
    store = store or _open_store()
    ctx = AgentContext(
        db=db,
        lease=lease,
        browser_ctx=engine.open_context(policy),
        provider=provider,
        policy=policy,
        role=role,
        mode=mode,
        model=model,
    )
    try:
        if role == "EXPLORER":
            agent = ExplorerAgent(lambda trace: publish_journey(db, lease, trace))
            result = agent.run(ctx)
        elif role == "FUNCTIONAL":

            def emit(candidate):
                finding_id = emit_candidate(db, lease, candidate)
                if finding_id is not None:
                    persist_candidate_evidence(
                        db,
                        lease,
                        finding_id,
                        candidate,
                        ctx.browser_ctx,
                        store,
                        policy_version=policy.redaction_policy_version,
                    )

            agent = FunctionalAgent(lambda: claim_journey(db, lease), emit)
            result, _journey = agent.run(ctx)
        else:
            raise ValueError(f"unsupported role {role}")
        _set_execution_state(db, lease, role, "COMPLETED")
        db.commit()
        return result
    except Exception:
        db.rollback()
        try:
            _set_execution_state(db, lease, role, "FAILED")
            db.commit()
        except Exception:
            db.rollback()
        raise
    finally:
        ctx.browser_ctx.close()


def _requeue_processing(client) -> None:
    """Return jobs left in the processing list by a crashed worker to the queue."""
    while client.rpoplpush(PROCESSING, QUEUE) is not None:
        pass


def process_job(db, job, engine, provider, store):
    if job.get("kind") == "VERIFY":
        return handle_verify_job(db, job, engine, store)
    return handle_job(db, job, engine, provider, store)


def _take_job(client):
    """Pop the next job in FIFO order into the processing list.

    Uses BLMOVE on Redis 6.2+; falls back to a bounded LPOP/RPUSH poll for
    older servers so local development on Redis 6 remains functional.
    """
    try:
        return client.blmove(QUEUE, PROCESSING, timeout=5, src="LEFT", dest="RIGHT")
    except Exception as exc:
        if "unknown command" not in str(exc).lower():
            raise
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        raw = client.lpop(QUEUE)
        if raw is not None:
            client.rpush(PROCESSING, raw)
            return raw
        time.sleep(0.1)
    return None


def consume_job(client, engine, provider, store, session_factory=SessionLocal) -> bool:
    """Move one job to the processing list, execute it, then acknowledge it."""
    raw_job = _take_job(client)
    if raw_job is None:
        return False
    job = json.loads(raw_job)
    try:
        with session_factory() as db:
            process_job(db, job, engine, provider, store)
    except StaleWorkerError:
        log_event("worker.stale_job", run_id=job.get("run_id"), role=job.get("role"))
    except Exception as exc:
        log_event(
            "worker.job_failed",
            run_id=job.get("run_id"),
            role=job.get("role"),
            error=str(exc),
        )
        raise
    client.lrem(PROCESSING, 1, raw_job)
    log_event(
        "worker.job_done",
        run_id=job.get("run_id"),
        role=job.get("role"),
        kind=job.get("kind"),
    )
    return True


def main() -> None:
    client = redis.Redis.from_url(
        os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True,
    )
    engine = build_browser_engine()
    provider = build_provider()
    store = _open_store()
    _requeue_processing(client)
    log_event("worker.started", queue=QUEUE)
    try:
        while True:
            consume_job(client, engine, provider, store)
    except KeyboardInterrupt:
        pass
    finally:
        engine.close()


if __name__ == "__main__":
    main()
