import pytest

from fynryx_contracts import RunPolicySnapshot
from security.ssrf import ForbiddenURL, validate_url


def policy():
    return RunPolicySnapshot(
        authorized_domains=["allowed.example"],
        mode="OBSERVE",
        budget={},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data",
        "http://127.0.0.1/",
        "http://[::1]/",
        "file:///etc/passwd",
    ],
)
def test_private_and_non_http_targets_are_blocked(url):
    with pytest.raises(ForbiddenURL):
        validate_url(url, policy())
