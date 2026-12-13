def evaluate(assertion, page) -> bool:
    kind = assertion.kind.value if hasattr(assertion.kind, "value") else str(assertion.kind)
    if kind == "TEXT_CONTAINS":
        actual = page.text(assertion.target)
        return assertion.expected in (actual or "")
    if kind == "ELEMENT_PRESENT":
        return page.has_element(assertion.target)
    if kind == "ELEMENT_ABSENT":
        return not page.has_element(assertion.target)
    return False
