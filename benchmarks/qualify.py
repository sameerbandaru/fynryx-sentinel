from dataclasses import dataclass, field


@dataclass
class QualificationResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    replaced_runs: list[str] = field(default_factory=list)
    frozen: bool = False


def qualify(batch):
    reasons = []
    replaced = []

    for run in batch.runs:
        if run.external_failure:
            if run.failed_run_id:
                replaced.append(run.failed_run_id)
            continue

        if run.product_failure:
            reasons.append(f"PRODUCT_FAILURE:{run.id}")

        if run.candidates == 0 and run.environment == "defective":
            reasons.append(f"ZERO_CANDIDATES_DEFECTIVE:{run.id}")

        if run.candidates == 0 and run.environment == "clean":
            coverage_ok = (
                run.execution_succeeded
                and run.coverage >= 0.60
                and run.completed_journeys >= 2
            )
            if not coverage_ok:
                reasons.append(f"ZERO_CANDIDATES_CLEAN_UNCERTIFIED:{run.id}")

    pending = any(
        finding.adjudication == "PA"
        for run in batch.runs
        for finding in run.findings
    )
    if pending:
        reasons.append("PENDING_ADJUDICATION")

    return QualificationResult(
        passed=not reasons,
        reasons=reasons,
        replaced_runs=replaced,
        frozen=(not pending and all(run.complete for run in batch.runs)),
    )
