"""Independent validation of AI-proposed expectations.

A model may propose a finding and an assertion, but only a reviewed rule (or
equivalent approved expectation source) can authorize a release blocker.
Rules live in the run policy snapshot under budget.approved_rules so the model
cannot alter them.
"""

import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation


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


def _expected_matches(kind: str, assertion_expected: str, rule_expected) -> bool:
    if kind == "NUMERIC_EQUALS":
        left = _number(assertion_expected)
        right = _number(rule_expected)
        if left is not None and right is not None:
            return left == right
    if kind == "URL_PATH_EQUALS":
        return str(assertion_expected).strip() == str(rule_expected).strip()
    return str(assertion_expected) == str(rule_expected)


def validate_expectation(assertion, policy) -> ExpectationCheck:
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
