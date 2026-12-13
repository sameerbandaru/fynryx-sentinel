from browser.locators import resolve_locator


def test_locator_prefers_role_and_name(page):
    loc = resolve_locator(page, {"strategy": "role_name", "role": "button", "name": "Book"})
    assert loc.count() == 1
