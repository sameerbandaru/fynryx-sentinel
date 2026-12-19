from fynryx_contracts import (
    AdjudicationOutcome,
    EvidenceCompleteness,
    VerificationStatus,
)

REQUIRED = {"screenshot", "trace", "action_log", "verification_attempts"}


def evaluate_evidence(finding) -> EvidenceCompleteness:
    for key in REQUIRED:
        artifact = finding.evidence.get(key)
        if artifact is None or artifact.redaction_status == "WITHHELD":
            return EvidenceCompleteness.INCOMPLETE
        if getattr(artifact, "readable", True) is False:
            return EvidenceCompleteness.INCOMPLETE
        if getattr(artifact, "hash_valid", True) is False:
            return EvidenceCompleteness.INCOMPLETE
    return EvidenceCompleteness.COMPLETE


def compute_release_eligible(finding, adjudication=None) -> bool:
    if finding.verification_status != VerificationStatus.CONFIRMED:
        return False
    if getattr(finding, "expectation_status", "VALIDATED") != "VALIDATED":
        return False
    if evaluate_evidence(finding) != EvidenceCompleteness.COMPLETE:
        return False
    if adjudication is not None and adjudication.outcome not in {
        AdjudicationOutcome.PTP,
        AdjudicationOutcome.NVF,
    }:
        return False
    return True


def evidence_completeness_rate(findings):
    reproduced = [
        f for f in findings if f.verification_status == VerificationStatus.CONFIRMED
    ]
    if not reproduced:
        return None
    complete = sum(
        evaluate_evidence(f) == EvidenceCompleteness.COMPLETE for f in reproduced
    )
    return complete / len(reproduced)


def freeze_evidence_completeness(finding) -> EvidenceCompleteness:
    frozen = evaluate_evidence(finding)
    finding.evidence_completeness = frozen
    return frozen
