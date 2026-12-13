from dataclasses import dataclass, field

from metrics import (
    candidate_confirmation_rate,
    discovery_rate,
    false_positive_prop_from_findings,
    release_eligible_rate,
    reproduction_success,
)


@dataclass
class BatchResult:
    batch_id: str
    runs: list = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def run_batch(config, executor):
    """Execute a predetermined batch and record every attempt, including failures."""
    result = BatchResult(batch_id=config["batch_id"])
    for run_config in config["runs"]:
        result.runs.append(executor(run_config))
    result.metrics = compute_metrics(result.runs)
    return result


def compute_metrics(runs):
    findings = [f for run in runs for f in getattr(run, "findings", [])]
    confirmed = sum(f.verification_status == "CONFIRMED" for f in findings)
    evaluable = sum(f.verification_status != "INCONCLUSIVE" for f in findings)
    return {
        "discovery_rate": discovery_rate(
            sum(f.adjudication == "PTP" for f in findings),
            sum(getattr(run, "planted_defects", 0) for run in runs),
        ),
        "false_positive_prop": false_positive_prop_from_findings(findings),
        "reproduction_success": reproduction_success(confirmed, evaluable),
        "candidate_confirmation_rate": candidate_confirmation_rate(
            confirmed, len(findings)
        ),
        "release_eligible_rate": release_eligible_rate(findings),
    }
