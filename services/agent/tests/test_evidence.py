from verifier.evidence import (
    compute_release_eligible,
    evaluate_evidence,
    evidence_completeness_rate,
    freeze_evidence_completeness,
)


def test_missing_screenshot_prevents_release_eligibility(confirmed_finding):
    confirmed_finding.evidence.pop("screenshot")
    assert evaluate_evidence(confirmed_finding) == "INCOMPLETE"
    assert compute_release_eligible(confirmed_finding) is False


def test_withheld_artifact_prevents_release_eligibility(confirmed_finding, withheld):
    confirmed_finding.evidence["trace"] = withheld
    assert compute_release_eligible(confirmed_finding) is False


def test_complete_evidence_and_confirmed_is_eligible(confirmed_finding):
    assert compute_release_eligible(confirmed_finding) is True


def test_completeness_denominator_includes_all_reproduced(findings):
    assert evidence_completeness_rate(findings) == 0.5


def test_evidence_completeness_is_frozen_at_finalization(confirmed_finding):
    frozen = freeze_evidence_completeness(confirmed_finding)
    confirmed_finding.evidence.pop("screenshot")
    assert frozen == "COMPLETE"
