import pytest
from agent_helpers import assertion, trace_to
from verifier.matrix import classify
from verifier.replay import replay


@pytest.mark.parametrize(
    "a1,a2,expected",
    [
        ("REPRODUCED", "REPRODUCED", "CONFIRMED"),
        ("REPRODUCED", "NOT_REPRODUCED", "INTERMITTENT"),
        ("NOT_REPRODUCED", "REPRODUCED", "INTERMITTENT"),
        ("NOT_REPRODUCED", "NOT_REPRODUCED", "UNVERIFIED"),
        ("REPRODUCED", "EXECUTION_FAILED", "INCONCLUSIVE"),
        ("NOT_REPRODUCED", "EXECUTION_FAILED", "INCONCLUSIVE"),
        ("EXECUTION_FAILED", "REPRODUCED", "INCONCLUSIVE"),
        ("EXECUTION_FAILED", "NOT_REPRODUCED", "INCONCLUSIVE"),
        ("EXECUTION_FAILED", "EXECUTION_FAILED", "INCONCLUSIVE"),
    ],
)
def test_matrix(a1, a2, expected):
    assert classify(a1, a2).value == expected


def test_assertion_mismatch_is_reproduced(page):
    # The assertion encodes the expected behavior that failed at emission time.
    assert (
        replay(trace_to(page, "/checkout"), assertion("#total", "120.00"), page)
        == "REPRODUCED"
    )


def test_assertion_match_is_not_reproduced(page):
    assert (
        replay(trace_to(page, "/checkout"), assertion("#total", "0.00"), page)
        == "NOT_REPRODUCED"
    )


def test_precondition_failure_is_execution_failed(page):
    assert (
        replay(trace_to(page, "/missing"), assertion("#total", "120.00"), page)
        == "EXECUTION_FAILED"
    )
