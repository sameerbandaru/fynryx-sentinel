import pytest
from compare_builds import compare
from services.regression import render_regression_test
from support.partial_fix_app import serve_fixture

PLAYWRIGHT = (
    __import__("pathlib").Path(__file__).resolve().parents[2]
    / "apps"
    / "web"
    / "node_modules"
    / ".bin"
    / "playwright"
)
requires_chromium = pytest.mark.skipif(
    not (PLAYWRIGHT.exists() or PLAYWRIGHT.with_suffix(".cmd").exists()),
    reason="Playwright browser runner not installed",
)


def _rule(unit_fare="120.00", options=("1", "2", "3", "4")):
    return {
        "id": "checkout-fare",
        "kind": "QUANTITY_UNIT_FARE",
        "target_url": "http://demo-booking/checkout",
        "route": "/checkout",
        "quantity_control": "Seats",
        "result_target": "#total",
        "unit_fare": unit_fare,
        "precision": 2,
        "promotion_condition": "none",
        "options": list(options),
        "max_cases": 4,
        "source": "docs/rules/checkout.md",
        "version": "1",
    }


def _case_spec(tmp_path, quantity, expected, rule_id="checkout-fare"):
    assertion = {
        "kind": "NUMERIC_EQUALS",
        "target": "#total",
        "expected": expected,
    }
    finding = {
        "id": f"{rule_id}:q={quantity}",
        "run_id": "r1",
        "title": f"Total for {quantity} seats",
        "expected": f"{quantity} seats cost {expected}",
        "actual": "observed mismatch",
        "verification_status": "CONFIRMED",
        "evidence_completeness": "COMPLETE",
        "expectation_status": "VALIDATED",
        "assertion": assertion,
    }
    trace = [
        {
            "tool": "navigate",
            "params": {"url": "http://example.test/checkout"},
            "locator": {"strategy": "role_name", "role": "button", "name": "navigate"},
            "preconditions": {},
        },
        {
            "tool": "select_option",
            "params": {"ref": "Seats", "value": str(quantity)},
            "locator": {"strategy": "role_name", "role": "combobox", "name": "Seats"},
            "preconditions": {},
        },
    ]
    spec = tmp_path / f"{rule_id}-q{quantity}.spec.ts"
    spec.write_bytes(render_regression_test(finding, trace).encode("utf-8"))
    return spec


@requires_chromium
def test_partial_fix_three_seats_passes_four_seats_fails(tmp_path):
    partial_server, partial_url = serve_fixture(fare=120, failing_quantity=4)
    clean_server, clean_url = serve_fixture(fare=120, failing_quantity=None)
    try:
        cases = {
            "1": "120.00",
            "2": "240.00",
            "3": "360.00",
            "4": "480.00",
        }
        decisions = {}
        for quantity, expected in cases.items():
            spec = _case_spec(tmp_path, quantity, expected)
            result = compare(str(spec), partial_url, clean_url, attempts=2)
            decisions[quantity] = result["decision"]
            assert result["file_unchanged"] is True
            if quantity == "3":
                assert result["decision"] == "BOTH_PASS"
                assert [r["status"] for r in result["candidate_runs"]] == [
                    "passed",
                    "passed",
                ]
                assert result["candidate_runs"][0]["measurement"]["actual"] == "360.00"
            elif quantity == "4":
                assert result["decision"] == "REGRESSION"
                assert [r["status"] for r in result["candidate_runs"]] == [
                    "assertion_failed",
                    "assertion_failed",
                ]
                assert [
                    r["measurement"]["actual"] for r in result["candidate_runs"]
                ] == ["120.00", "120.00"]
                assert [r["status"] for r in result["reference_runs"]] == [
                    "passed",
                    "passed",
                ]
                assert result["reference_runs"][0]["measurement"]["actual"] == "480.00"
            else:
                assert result["decision"] == "BOTH_PASS"
        assert decisions == {
            "1": "BOTH_PASS",
            "2": "BOTH_PASS",
            "3": "BOTH_PASS",
            "4": "REGRESSION",
        }
    finally:
        partial_server.shutdown()
        clean_server.shutdown()


@requires_chromium
def test_rule_detection_generalizes_to_new_fare_and_failing_quantity(tmp_path):
    partial_server, partial_url = serve_fixture(fare=200, failing_quantity=2)
    clean_server, clean_url = serve_fixture(fare=200, failing_quantity=None)
    try:
        spec = _case_spec(tmp_path, "2", "400.00", rule_id="fare-200")
        result = compare(str(spec), partial_url, clean_url, attempts=2)
        assert result["decision"] == "REGRESSION"
        assert [r["status"] for r in result["candidate_runs"]] == [
            "assertion_failed",
            "assertion_failed",
        ]
        assert result["candidate_runs"][0]["measurement"]["actual"] == "200.00"
        assert result["candidate_runs"][0]["measurement"]["expected"] == "400.00"
        assert [r["status"] for r in result["reference_runs"]] == ["passed", "passed"]
        assert result["reference_runs"][0]["measurement"]["actual"] == "400.00"
    finally:
        partial_server.shutdown()
        clean_server.shutdown()
