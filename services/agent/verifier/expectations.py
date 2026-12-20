"""Independent validation of AI-proposed expectations.

A model may propose a finding and an assertion, but only a reviewed rule (or
equivalent approved expectation source) can authorize a release blocker.
Rules live in the run policy snapshot under budget.approved_rules so the model
cannot alter them.

Supported rule kinds:
- literal assertions: TEXT_CONTAINS, NUMERIC_EQUALS, ELEMENT_PRESENT,
  ELEMENT_ABSENT, URL_PATH_EQUALS
- QUANTITY_UNIT_FARE: derive expected values outside the model from a reviewed
  quantity control, unit fare, precision, promotion condition and supported
  option list (capped at four inputs for the first release).
"""

import re
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from urllib.parse import urlsplit

SUPPORTED_RULE_KINDS = {
    "TEXT_CONTAINS",
    "NUMERIC_EQUALS",
    "ELEMENT_PRESENT",
    "ELEMENT_ABSENT",
    "URL_PATH_EQUALS",
    "QUANTITY_UNIT_FARE",
}
MAX_CASES = 4


@dataclass(frozen=True)
class ExpectationCheck:
    status: str  # VALIDATED | REJECTED | UNREVIEWED
    reason: str
    rule: dict | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def _norm(value) -> str:
    return str(value or "").strip().lower()


def _kind(assertion) -> str:
    value = getattr(assertion, "kind", "")
    return value.value if hasattr(value, "value") else str(value)


def _number(value):
    text = re.sub(r"[^0-9.\-]", "", str(value or "").replace(",", ""))
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _format_amount(value: Decimal, precision: int) -> str:
    quantum = Decimal(1).scaleb(-precision)
    return format(value.quantize(quantum, rounding=ROUND_HALF_UP), "f")


def derive_cases(rule: dict) -> list[dict]:
    """Derive expected quantity cases outside the model."""
    if not isinstance(rule, dict) or rule.get("kind") != "QUANTITY_UNIT_FARE":
        raise ValueError("rule is not QUANTITY_UNIT_FARE")
    unit_fare = _number(rule.get("unit_fare"))
    if unit_fare is None or unit_fare <= 0:
        raise ValueError("unit_fare must be a positive decimal")
    precision = rule.get("precision", 2)
    if isinstance(precision, bool) or not isinstance(precision, int) or not 0 <= precision <= 4:
        raise ValueError("precision must be an integer between 0 and 4")
    options = rule.get("options")
    if not isinstance(options, list) or not options or len(options) > MAX_CASES:
        raise ValueError(f"options must contain 1 to {MAX_CASES} supported quantities")
    max_cases = rule.get("max_cases", MAX_CASES)
    if isinstance(max_cases, bool) or not isinstance(max_cases, int) or not 1 <= max_cases <= MAX_CASES:
        raise ValueError(f"max_cases must be between 1 and {MAX_CASES}")
    cases = []
    seen = set()
    for raw in options[:max_cases]:
        quantity = _number(raw)
        if quantity is None or quantity <= 0:
            raise ValueError(f"invalid quantity option: {raw!r}")
        if quantity in seen:
            raise ValueError(f"duplicate quantity option: {raw!r}")
        seen.add(quantity)
        expected = _format_amount(unit_fare * quantity, precision)
        cases.append(
            {
                "case_id": f"{rule.get('id', 'rule')}:q={raw}",
                "quantity": str(raw),
                "expected": expected,
                "quantity_control": rule.get("quantity_control", ""),
                "result_target": rule.get("result_target", ""),
                "route": rule.get("route", ""),
                "promotion_condition": rule.get("promotion_condition", "none"),
            }
        )
    return cases


def _selected_quantity(trace, rule: dict) -> tuple[str | None, str | None]:
    control = _norm(rule.get("quantity_control"))
    if not control or not isinstance(trace, list):
        return None, "quantity control is not configured or trace is missing"
    selected = None
    for step in trace:
        if not isinstance(step, dict) or step.get("tool") != "select_option":
            continue
        params = step.get("params") or {}
        ref = _norm(params.get("ref") or params.get("name"))
        locator = step.get("locator") or {}
        name = _norm(locator.get("name") or locator.get("test_id"))
        if control in {ref, name}:
            selected = params.get("value")
    if selected is None:
        return None, f"quantity readback missing for control {rule.get('quantity_control')!r}"
    return str(selected), None


def _promotion_interacted(trace, rule: dict) -> bool:
    control = _norm(rule.get("promotion_control"))
    if not control or not isinstance(trace, list):
        return False
    for step in trace:
        if not isinstance(step, dict):
            continue
        params = step.get("params") or {}
        if step.get("tool") in {"type", "select_option", "click"}:
            values = {
                _norm(params.get("ref")),
                _norm(params.get("text")),
                _norm(params.get("value")),
            }
            locator = step.get("locator") or {}
            values.add(_norm(locator.get("name")))
            if control in values:
                return True
    return False


def _validate_quantity_rule(assertion, rule: dict, trace) -> ExpectationCheck:
    try:
        cases = derive_cases(rule)
    except ValueError as exc:
        return ExpectationCheck("REJECTED", f"invalid approved rule: {exc}", rule=rule)
    kind = _kind(assertion)
    target = _norm(getattr(assertion, "target", ""))
    if kind != "NUMERIC_EQUALS" or target != _norm(rule.get("result_target")):
        return ExpectationCheck(
            "REJECTED",
            "assertion does not match the approved quantity rule kind/target",
            rule=rule,
        )
    selected, error = _selected_quantity(trace, rule)
    if error:
        return ExpectationCheck("REJECTED", error, rule=rule)
    option_values = {_number(case["quantity"]) for case in cases}
    selected_number = _number(selected)
    if selected_number is None or selected_number not in option_values:
        return ExpectationCheck(
            "REJECTED",
            f"selected quantity {selected!r} is outside the approved options",
            rule=rule,
        )
    promotion_condition = rule.get("promotion_condition", "none")
    if promotion_condition == "none" and _promotion_interacted(trace, rule):
        return ExpectationCheck(
            "REJECTED",
            "promotion state is out of scope for a no-promotion rule",
            rule=rule,
        )
    matching_case = next(
        case for case in cases if _number(case["quantity"]) == selected_number
    )
    expected = str(getattr(assertion, "expected", ""))
    if _number(expected) is None or _number(expected) != _number(matching_case["expected"]):
        return ExpectationCheck(
            "REJECTED",
            (
                f"assertion expects {expected!r} but approved rule "
                f"{rule.get('id', 'rule')} requires {matching_case['expected']!r} "
                f"for quantity {selected!r}"
            ),
            rule=rule,
        )
    return ExpectationCheck(
        "VALIDATED",
        f"matches approved rule {rule.get('id', 'rule')} for quantity {selected}",
        rule=rule,
    )


def validate_expectation(assertion, policy, trace=None) -> ExpectationCheck:
    rules = []
    if policy is not None:
        budget = getattr(policy, "budget", None) or {}
        rules = budget.get("approved_rules") or []
    if not isinstance(rules, list) or not rules:
        return ExpectationCheck(
            "UNREVIEWED",
            "no approved expectation rule configured for this run",
        )
    kind = _kind(assertion)
    target = _norm(getattr(assertion, "target", ""))
    quantity_rules = [
        rule
        for rule in rules
        if isinstance(rule, dict) and rule.get("kind") == "QUANTITY_UNIT_FARE"
    ]
    if quantity_rules:
        rule = quantity_rules[0]
        if kind == "NUMERIC_EQUALS" and target == _norm(rule.get("result_target")):
            return _validate_quantity_rule(assertion, rule, trace)
    matches = [
        rule
        for rule in rules
        if isinstance(rule, dict)
        and _norm(rule.get("kind")) == _norm(kind)
        and _norm(rule.get("target")) == target
    ]
    if not matches:
        return ExpectationCheck(
            "UNREVIEWED",
            f"no approved rule matches {kind} on {getattr(assertion, 'target', '')}",
        )
    expected = str(getattr(assertion, "expected", ""))
    for rule in matches:
        if _expected_matches(kind, expected, rule.get("expected", "")):
            scope_error = _literal_scope_error(rule, trace)
            if scope_error:
                return ExpectationCheck("REJECTED", scope_error, rule=rule)
            return ExpectationCheck(
                "VALIDATED",
                f"matches approved rule {rule.get('id', 'rule')}",
                rule=rule,
            )
    rule = matches[0]
    return ExpectationCheck(
        "REJECTED",
        (
            f"assertion expects {expected!r} but approved rule "
            f"{rule.get('id', 'rule')} requires {rule.get('expected', '')!r}"
        ),
        rule=rule,
    )


def _url_identity(url: str) -> tuple[str, str, str] | None:
    parsed = urlsplit(str(url or ""))
    if not parsed.scheme or not parsed.netloc:
        return None
    return (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/") or "/")


def _literal_scope_error(rule: dict, trace) -> str | None:
    required_tools = rule.get("required_tools") or []
    target_url = rule.get("target_url")
    if not required_tools and not target_url:
        return None
    if not isinstance(trace, list) or not trace:
        return "rule scope requires a recorded trace"
    tools = {step.get("tool") for step in trace if isinstance(step, dict)}
    for tool in required_tools:
        if tool not in tools:
            return f"rule scope requires action {tool!r} in the trace"
    if target_url:
        expected_identity = _url_identity(target_url)
        navigated = {
            _url_identity((step.get("params") or {}).get("url", ""))
            for step in trace
            if isinstance(step, dict) and step.get("tool") == "navigate"
        }
        if expected_identity not in navigated:
            return f"rule scope requires navigating to {target_url!r}"
    return None


def _expected_matches(kind: str, assertion_expected: str, rule_expected) -> bool:
    if kind == "NUMERIC_EQUALS":
        left = _number(assertion_expected)
        right = _number(rule_expected)
        if left is not None and right is not None:
            return left == right
    if kind == "URL_PATH_EQUALS":
        return str(assertion_expected).strip() == str(rule_expected).strip()
    return str(assertion_expected) == str(rule_expected)
