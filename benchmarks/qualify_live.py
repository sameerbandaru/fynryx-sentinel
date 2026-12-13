from dataclasses import dataclass, field


@dataclass
class LiveQualificationResult:
    batch_id: str
    runs: list = field(default_factory=list)
    preserved_attempts: int = 0
    medians: dict = field(default_factory=dict)
    variability: dict = field(default_factory=dict)


def qualify_live(batch):
    """Run a predetermined live batch; every attempted run is preserved."""
    result = LiveQualificationResult(
        batch_id=batch.batch_id,
        runs=list(batch.runs),
        preserved_attempts=len(batch.runs),
    )
    for metric in ("discovery_rate", "false_positive_prop", "reproduction_success"):
        values = [getattr(run, metric, None) for run in batch.runs]
        values = [value for value in values if value is not None]
        if values:
            ordered = sorted(values)
            result.medians[metric] = ordered[len(ordered) // 2]
            result.variability[metric] = max(values) - min(values)
    return result
