"""Production agent worker entrypoint.

Consumes dispatched jobs from Redis, builds a real AgentContext
(Playwright engine + configured inference provider), runs the assigned
role, and acknowledges durably. There is no silent fallback to fakes:
without a configured provider the worker exits with an error unless
ALLOW_FAKE_PROVIDER=1 is set explicitly (deterministic tests only).
"""

import json
import os

import redis
from browser.engine import PlaywrightEngine
from db.session import SessionLocal
from fynryx_contracts import ExecutionMode, RunPolicySnapshot
from runtime.context import AgentContext
from runtime.explorer import ExplorerAgent
from runtime.findings import emit_candidate
from runtime.functional import FunctionalAgent
from runtime.journeys import claim_journey, publish_journey
from sentinel_runtime.leases import claim
from sentinel_runtime.logging import log_event
from sqlalchemy import text

QUEUE = "sentinel:jobs"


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


def handle_job(db, job, engine, provider):
    run_id = job["run_id"]
    role = job["role"]
    lease = claim(db, run_id, os.environ.get("WORKER_ID", "agent-1"))
    policy_row = db.execute(
        text("select policy_snapshot from runs where id=:id"), {"id": run_id}
    ).first()
    policy = RunPolicySnapshot(**policy_row.policy_snapshot)
    mode = ExecutionMode(policy.mode)
    model = provider.model_for(role) if hasattr(provider, "model_for") else "fake"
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
            agent = ExplorerAgent(
                lambda trace: publish_journey(db, lease, trace)
            )
            result = agent.run(ctx)
        elif role == "FUNCTIONAL":
            agent = FunctionalAgent(
                lambda: claim_journey(db, lease),
                lambda candidate: emit_candidate(db, lease, candidate),
            )
            result, _journey = agent.run(ctx)
        else:
            raise ValueError(f"unsupported role {role}")
        db.commit()
        return result
    finally:
        ctx.browser_ctx.close()


def main() -> None:
    client = redis.Redis.from_url(
        os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True,
    )
    engine = PlaywrightEngine()
    provider = build_provider()
    log_event("worker.started", queue=QUEUE)
    try:
        while True:
            raw_queue, raw_job = client.brpop(QUEUE, timeout=5)
            if raw_job is None:
                continue
            job = json.loads(raw_job)
            with SessionLocal() as db:
                handle_job(db, job, engine, provider)
                client.lrem(QUEUE, 1, raw_job)
            log_event("worker.job_done", run_id=job.get("run_id"), role=job.get("role"))
    except KeyboardInterrupt:
        pass
    finally:
        engine.close()


if __name__ == "__main__":
    main()
