from agent_helpers import action, read_only, snapshot
from fynryx_contracts import ExecutionMode
from security.policy_gate import authorize


def test_observe_blocks_click():
    d = authorize(ExecutionMode.OBSERVE, action("click", ref="buy"), snapshot())
    assert d.verdict == "DENY"


def test_observe_allows_read_only_assert():
    d = authorize(ExecutionMode.OBSERVE, action("assert", assertion=read_only()), snapshot())
    assert d.verdict == "ALLOW"


def test_unknown_state_changing_navigation_fails_closed():
    d = authorize(
        ExecutionMode.OBSERVE,
        action("navigate", url="/checkout/confirm"),
        snapshot(),
    )
    assert d.verdict == "DENY"


def test_payment_route_denied_in_all_modes():
    for mode in ExecutionMode:
        d = authorize(mode, action("click", ref="pay"), snapshot(route="/payment"))
        assert d.verdict == "DENY"


def test_destructive_classified_from_route_not_method():
    d = authorize(
        ExecutionMode.SAFE_TEST,
        action("navigate", url="/account/delete"),
        snapshot(),
    )
    assert d.verdict == "DENY"
