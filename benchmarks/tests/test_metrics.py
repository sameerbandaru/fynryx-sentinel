from types import SimpleNamespace

import pytest

from metrics import (
    candidate_confirmation_rate,
    discovery_rate,
    false_positive_prop,
    false_positive_prop_from_findings,
    release_eligible_rate,
    reproduction_success,
)


def finding(outcome, release_eligible):
    return SimpleNamespace(adjudication=outcome, release_eligible=release_eligible)


def test_discovery_denominator_is_total_planted():
    assert discovery_rate(unique_confirmed_planted=9, total_planted=15) == 0.6
    assert discovery_rate(0, 15) == 0.0


def test_intermittent_does_not_count_as_discovered():
    assert discovery_rate(unique_confirmed_planted=8, total_planted=15) == pytest.approx(
        0.5333, rel=1e-3
    )


def test_zero_denominator_reports_none():
    assert false_positive_prop(0, 0) is None


def test_reproduction_and_confirmation_reported_together():
    r = reproduction_success(confirmed=9, evaluable=10)
    c = candidate_confirmation_rate(confirmed=9, all_candidates=20)
    assert (r, c) == (0.9, 0.45)


def test_adjudicated_fp_is_not_filtered_by_release_eligibility():
    findings = [
        finding(outcome="FP", release_eligible=False),
        finding(outcome="PTP", release_eligible=True),
        finding(outcome="NVF", release_eligible=True),
    ]
    assert false_positive_prop_from_findings(findings) == pytest.approx(1 / 3)


def test_release_eligible_is_reported_as_its_own_population():
    findings = [
        finding(outcome="PTP", release_eligible=False),
        finding(outcome="PTP", release_eligible=True),
    ]
    assert release_eligible_rate(findings) == 0.5
