"""Read-only visibility into server-side configuration.

Secrets (provider keys, database/Redis passwords, signing secrets) are never
returned. Values are read from the process environment, matching the runtime.
"""

import os

from fastapi import APIRouter
from sentinel_runtime.integrations.plane import plane_config_status

router = APIRouter()


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


@router.get("/settings")
def get_settings():
    return {
        "budgets": {
            "run_limit_units": _int("RUN_BUDGET_UNITS", 200),
            "daily_limit_units": _int("DAILY_BUDGET_UNITS", 2000),
            "max_concurrent_runs": _int("MAX_CONCURRENT_RUNS", 2),
            "max_agents_per_run": _int("MAX_AGENTS_PER_RUN", 2),
            "max_actions_per_agent": _int("MAX_ACTIONS_PER_AGENT", 100),
            "max_pages_per_agent": _int("MAX_PAGES_PER_AGENT", 50),
            "max_run_seconds": _int("MAX_RUN_SECONDS", 900),
            "verification_reserve_pct": _int("VERIFICATION_RESERVE_PCT", 30),
            "max_recovery_attempts": _int("MAX_RECOVERY_ATTEMPTS", 2),
        },
        "retention_days": {
            "artifacts": _int("ARTIFACT_RETENTION_DAYS", 30),
            "runs": _int("RUN_RETENTION_DAYS", 90),
            "benchmarks": _int("BENCHMARK_RETENTION_DAYS", 180),
        },
        "inference": {
            "base_url": os.environ.get("INFERENCE_BASE_URL", "https://api.openai.com/v1"),
            "models": {
                "EXPLORER": os.environ.get("MODEL_EXPLORE", ""),
                "FUNCTIONAL": os.environ.get("MODEL_FUNCTIONAL", ""),
                "VERIFIER": os.environ.get("MODEL_VERIFY", ""),
            },
            "provider_configured": bool(os.environ.get("INFERENCE_API_KEY")),
        },
        "redaction_policy_version": "v1",
        "integrations": {
            "plane": plane_config_status(),
        },
    }
