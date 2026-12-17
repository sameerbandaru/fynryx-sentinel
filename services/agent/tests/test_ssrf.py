import pytest
from agent_helpers import policy
from security.ssrf import ForbiddenURL, validate_redirect_chain, validate_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://10.0.0.5/",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://2130706433/",
        "http://0x7f000001/",
        "file:///etc/passwd",
        "http://user:pass@example.com/",
    ],
)
def test_blocks_ssrf_forms(url):
    with pytest.raises(ForbiddenURL):
        validate_url(url, policy())


def test_redirect_hop_revalidated():
    with pytest.raises(ForbiddenURL):
        validate_redirect_chain(
            ["https://allowed.example/a", "http://127.0.0.1/"], policy()
        )


def test_dns_rebinding_resolved_addresses_checked(monkeypatch):
    monkeypatch.setattr("security.ssrf.resolve", lambda host: ["10.0.0.9"])
    with pytest.raises(ForbiddenURL):
        validate_url("https://rebind.example/", policy())


def test_allowlisted_demo_route_is_permitted():
    validate_url("http://demo-booking:3000/search", policy(allow=["demo-booking"]))
