"""Deterministic assertion evaluation.

Distinguishes a genuinely violated expectation from an assertion that could not
be evaluated at all (missing target, unsupported kind, page not ready, etc.).
The verifier must never turn an unevaluable assertion into a reproduced defect.
"""

import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

SUPPORTED_KINDS = {
    "TEXT_CONTAINS",
    "NUMERIC_EQUALS",
    "ELEMENT_PRESENT",
    "ELEMENT_ABSENT",
    "URL_PATH_EQUALS",
}
UNSUPPORTED_REASON = "unsupported assertion kind"


@dataclass(frozen=True)
class AssertionEvaluation:
    outcome: str  # MET | VIOLATED | NOT_EVALUABLE | EXECUTION_FAILED
    kind: str
    target: str
    expected: str
    actual: str | None = None
    reason: str | None = None

    @property
    def met(self) -> bool:
        return self.outcome == "MET"

    @property
    def violated(self) -> bool:
        return self.outcome == "VIOLATED"

    def as_dict(self) -> dict:
        return asdict(self)


class PageStateAdapter:
    """Adapter for PageState observations (functional agent discovery)."""

    def __init__(self, state):
        self._state = state

    @property
    def url(self):
        return self._state.url

    def text(self, target: str):
        return self._state.text(target)

    def has_element(self, name: str) -> bool:
        return name.lstrip("#") in (self._state.dom or {})

    def is_ready(self) -> bool:
        url = getattr(self._state, "url", "") or ""
        return bool(url and url != "about:blank" and getattr(self._state, "dom", None))


def _kind(assertion) -> str:
    value = getattr(assertion, "kind", "")
    return value.value if hasattr(value, "value") else str(value)


def _parse_number(value) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    # Keep digits, decimal point and minus sign; strip currency symbols / words.
    text = re.sub(r"[^0-9.\-]", "", text)
    if not text or text in {"-", ".", "-."}:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _page_ready(page) -> bool:
    if hasattr(page, "is_ready"):
        return bool(page.is_ready())
    url = getattr(page, "url", None)
    if url is not None and url in {"", "about:blank"}:
        return False
    return True


def evaluate(assertion, page) -> AssertionEvaluation:
    kind = _kind(assertion)
    target = str(getattr(assertion, "target", ""))
    expected = str(getattr(assertion, "expected", ""))
    if kind not in SUPPORTED_KINDS:
        return AssertionEvaluation(
            "NOT_EVALUABLE",
            kind,
            target,
            expected,
            reason=f"{UNSUPPORTED_REASON}: {kind}",
        )
    try:
        if kind == "TEXT_CONTAINS":
            actual = page.text(target)
            if actual is None:
                return AssertionEvaluation(
                    "NOT_EVALUABLE",
                    kind,
                    target,
                    expected,
                    reason=f"target not found: {target}",
                )
            outcome = "MET" if expected in str(actual) else "VIOLATED"
            return AssertionEvaluation(outcome, kind, target, expected, actual=str(actual))

        if kind == "NUMERIC_EQUALS":
            actual = page.text(target)
            if actual is None:
                return AssertionEvaluation(
                    "NOT_EVALUABLE",
                    kind,
                    target,
                    expected,
                    reason=f"target not found: {target}",
                )
            expected_number = _parse_number(expected)
            actual_number = _parse_number(actual)
            if expected_number is None:
                return AssertionEvaluation(
                    "NOT_EVALUABLE",
                    kind,
                    target,
                    expected,
                    actual=str(actual),
                    reason=f"expected value is not numeric: {expected!r}",
                )
            if actual_number is None:
                return AssertionEvaluation(
                    "NOT_EVALUABLE",
                    kind,
                    target,
                    expected,
                    actual=str(actual),
                    reason=f"observed value is not numeric: {actual!r}",
                )
            outcome = "MET" if expected_number == actual_number else "VIOLATED"
            return AssertionEvaluation(outcome, kind, target, expected, actual=str(actual))

        if kind == "URL_PATH_EQUALS":
            raw_url = getattr(page, "url", None)
            if callable(raw_url):
                raw_url = raw_url()
            if raw_url is None:
                current = getattr(page, "current", None)
                raw_url = current if isinstance(current, str) else ""
            if not raw_url or raw_url == "about:blank":
                return AssertionEvaluation(
                    "NOT_EVALUABLE",
                    kind,
                    target,
                    expected,
                    reason="page has no URL",
                )
            actual_path = urlsplit(str(raw_url)).path or "/"
            outcome = "MET" if actual_path == expected else "VIOLATED"
            return AssertionEvaluation(
                outcome, kind, target, expected, actual=actual_path
            )

        if kind in {"ELEMENT_PRESENT", "ELEMENT_ABSENT"}:
            if not _page_ready(page):
                return AssertionEvaluation(
                    "NOT_EVALUABLE",
                    kind,
                    target,
                    expected,
                    reason="page is not ready",
                )
            present = bool(page.has_element(target))
            if kind == "ELEMENT_PRESENT":
                outcome = "MET" if present else "VIOLATED"
            else:
                outcome = "MET" if not present else "VIOLATED"
            return AssertionEvaluation(
                outcome,
                kind,
                target,
                expected,
                actual="present" if present else "absent",
            )
    except Exception as exc:  # pragma: no cover - defensive boundary
        return AssertionEvaluation(
            "EXECUTION_FAILED",
            kind,
            target,
            expected,
            reason=f"{type(exc).__name__}: {exc}",
        )
    return AssertionEvaluation(
        "NOT_EVALUABLE", kind, target, expected, reason=f"{UNSUPPORTED_REASON}: {kind}"
    )
