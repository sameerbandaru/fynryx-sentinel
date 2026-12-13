class LocatorError(RuntimeError):
    pass


def resolve_locator(page, locator):
    strategy = locator["strategy"]
    if strategy == "role_name":
        found = page.get_by_role(locator["role"], name=locator["name"], exact=True)
        if found.count() != 1:
            raise LocatorError("role/name locator is not unique")
        return found
    if strategy == "test_id":
        found = page.get_by_test_id(locator["test_id"])
        if found.count() != 1:
            raise LocatorError("test id locator is not unique")
        return found
    if strategy == "css_fingerprint":
        candidate = page.locator(locator["css"])
        if candidate.count() == 1 and candidate.get_attribute("data-fp") == locator["fingerprint"]:
            return candidate
        raise LocatorError("css fingerprint mismatch")
    raise LocatorError(f"unknown strategy {strategy}")
