from types import SimpleNamespace

import pytest
from agent_helpers import assertion, trace_to
from browser.interface import PageState
from fynryx_contracts import ObservableAssertion
from verifier.assertions import PageStateAdapter, evaluate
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


def test_url_path_assertion_compares_exact_path():
    page = SimpleNamespace(url="http://demo-booking/login", current="/login")
    assertion = ObservableAssertion(
        kind="URL_PATH_EQUALS", target="path", expected="/"
    )
    result = evaluate(assertion, page)
    assert result.outcome == "VIOLATED"
    assert result.actual == "/login"
    page.url = "http://demo-booking/"
    assert evaluate(assertion, page).outcome == "MET"


def test_url_path_assertion_is_not_evaluable_on_blank_page():
    page = SimpleNamespace(url="about:blank", current="/login")
    assertion = ObservableAssertion(kind="URL_PATH_EQUALS", target="path", expected="/")
    result = evaluate(assertion, page)
    assert result.outcome == "NOT_EVALUABLE"
    assert result.reason == "page has no URL"


def test_page_state_adapter_exposes_url_for_path_assertions():
    state = PageState(url="http://localhost:4011/login", dom={"title": "Login"})
    assertion = ObservableAssertion(kind="URL_PATH_EQUALS", target="path", expected="/")
    result = evaluate(assertion, PageStateAdapter(state))
    assert result.outcome == "VIOLATED"
    assert result.actual == "/login"
