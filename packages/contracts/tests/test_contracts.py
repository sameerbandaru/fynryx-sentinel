import pytest
from pydantic import ValidationError

from fynryx_contracts import (
    RunState,
    TerminationReason,
    FindingCategory,
    ObservableAssertion,
    ActionStep,
    FindingCandidate,
)


def test_run_state_values_are_frozen():
    assert {s.value for s in RunState} == {
        "QUEUED", "RUNNING", "VERIFYING", "FINALIZING", "COMPLETED",
        "FAILED", "CANCELLED", "TIMED_OUT", "BUDGET_EXCEEDED",
    }


def test_termination_reasons_are_explicit():
    assert TerminationReason.USER_CANCELLED.value == "USER_CANCELLED"
    assert TerminationReason.AUTHORIZATION_REVOKED.value == "AUTHORIZATION_REVOKED"


def test_assertion_requires_justified_expected_value():
    with pytest.raises(ValidationError):
        ObservableAssertion(kind="TEXT_CONTAINS", target="#total", expected="")


def test_action_step_requires_stable_locator_and_preconditions():
    step = ActionStep(
        tool="click",
        params={"ref": "submit"},
        locator={"strategy": "role_name", "role": "button", "name": "Book"},
        preconditions={"url_pattern": "/checkout", "element_present": "Book"},
    )
    assert step.locator.strategy == "role_name"


def test_candidate_never_carries_confirmed_status():
    c = FindingCandidate(
        category=FindingCategory.FUNCTIONAL,
        title="Confirmation total wrong",
        expected="Total equals fare",
        actual="Total is 0.00",
        assertion=ObservableAssertion(kind="TEXT_CONTAINS", target="#total", expected="120.00"),
        trace=[],
    )
    assert not hasattr(c, "verification_status")
