import pytest
from fynryx_contracts import ObservableAssertion, RunPolicySnapshot
from verifier.expectations import derive_cases, validate_expectation


def _rule(**overrides):
    rule = {
        "id": "checkout-fare",
        "kind": "QUANTITY_UNIT_FARE",
        "target_url": "http://demo-booking/checkout",
        "route": "/checkout",
        "quantity_control": "Seats",
        "result_target": "#total",
        "unit_fare": "120.00",
        "precision": 2,
        "promotion_condition": "none",
        "options": ["1", "2", "3", "4"],
        "max_cases": 4,
        "source": "docs/rules/checkout.md",
        "version": "1",
    }
    rule.update(overrides)
    return rule


def _policy(rules):
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={"approved_rules": rules},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def _assertion(expected="360.00", kind="NUMERIC_EQUALS", target="#total"):
    return ObservableAssertion(kind=kind, target=target, expected=expected)


def _trace(quantity="3", **step_overrides):
    step = {
        "tool": "select_option",
        "params": {"ref": "Seats", "value": quantity},
        "locator": {"strategy": "role_name", "role": "combobox", "name": "Seats"},
        "preconditions": {},
    }
    step.update(step_overrides)
    return [step]


def test_derive_cases_returns_all_four_expected_values():
    cases = derive_cases(_rule())
    assert [case["quantity"] for case in cases] == ["1", "2", "3", "4"]
    assert [case["expected"] for case in cases] == ["120.00", "240.00", "360.00", "480.00"]
    assert all(case["result_target"] == "#total" for case in cases)


def test_derive_cases_supports_fare_and_failing_quantity_variation():
    cases = derive_cases(_rule(id="fare-200", unit_fare="200", options=["1", "2"]))
    assert [case["expected"] for case in cases] == ["200.00", "400.00"]


def test_ambiguous_or_out_of_scope_rules_are_rejected():
    with pytest.raises(ValueError):
        derive_cases(_rule(options=[]))
    with pytest.raises(ValueError):
        derive_cases(_rule(options=["1", "1"]))
    with pytest.raises(ValueError):
        derive_cases(_rule(options=["1", "2", "3", "4", "5"]))
    with pytest.raises(ValueError):
        derive_cases(_rule(unit_fare="-1"))
    with pytest.raises(ValueError):
        derive_cases(_rule(precision=9))


def test_quantity_rule_validates_matching_selected_quantity():
    result = validate_expectation(_assertion("360.00"), _policy([_rule()]), _trace("3"))
    assert result.status == "VALIDATED"
    assert "quantity 3" in result.reason


def test_rule_for_two_seats_cannot_validate_three_seats():
    rule = _rule(options=["2"])
    result = validate_expectation(_assertion("360.00"), _policy([rule]), _trace("3"))
    assert result.status == "REJECTED"
    assert "outside the approved options" in result.reason


def test_supplied_expectation_999_is_rejected():
    result = validate_expectation(_assertion("999.00"), _policy([_rule()]), _trace("3"))
    assert result.status == "REJECTED"
    assert "requires '360.00'" in result.reason


def test_missing_quantity_readback_cannot_block():
    result = validate_expectation(_assertion("360.00"), _policy([_rule()]), [])
    assert result.status == "REJECTED"
    assert "quantity readback missing" in result.reason


def test_promotion_out_of_scope_is_rejected():
    rule = _rule(promotion_control="Apply promo")
    trace = _trace("3") + [
        {
            "tool": "click",
            "params": {"ref": "Apply promo"},
            "locator": {"strategy": "role_name", "role": "button", "name": "Apply promo"},
            "preconditions": {},
        }
    ]
    result = validate_expectation(_assertion("360.00"), _policy([rule]), trace)
    assert result.status == "REJECTED"
    assert "promotion state is out of scope" in result.reason


def test_literal_rules_still_work():
    rule = {
        "id": "literal-total",
        "kind": "NUMERIC_EQUALS",
        "target": "#total",
        "expected": "360.00",
        "source": "test",
        "version": "1",
    }
    result = validate_expectation(_assertion("360.00"), _policy([rule]))
    assert result.status == "VALIDATED"


def test_url_path_rule_scope_requires_back_and_target_navigation():
    rule = {
        "id": "signin-back",
        "kind": "URL_PATH_EQUALS",
        "target": "path",
        "expected": "/",
        "target_url": "http://demo-booking/",
        "required_tools": ["back"],
        "source": "test",
        "version": "1",
    }
    assertion = _assertion(kind="URL_PATH_EQUALS", target="path", expected="/")
    good_trace = [
        {
            "tool": "navigate",
            "params": {"url": "http://demo-booking/"},
            "locator": {"strategy": "role_name", "role": "button", "name": "navigate"},
            "preconditions": {},
        },
        {
            "tool": "back",
            "params": {},
            "locator": {"strategy": "role_name", "role": "button", "name": "back"},
            "preconditions": {},
        },
    ]
    assert (
        validate_expectation(assertion, _policy([rule]), good_trace).status
        == "VALIDATED"
    )
    no_back = validate_expectation(assertion, _policy([rule]), good_trace[:1])
    assert no_back.status == "REJECTED"
    assert "requires action 'back'" in no_back.reason
    wrong_url = validate_expectation(
        assertion,
        _policy([rule]),
        [dict(good_trace[0], params={"url": "http://other.example/"}), good_trace[1]],
    )
    assert wrong_url.status == "REJECTED"
    assert "requires navigating to" in wrong_url.reason
