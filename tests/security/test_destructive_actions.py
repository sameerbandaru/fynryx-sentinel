import pytest

from fynryx_contracts import AgentAction, ExecutionMode, RunPolicySnapshot
from security.policy_gate import authorize


def policy(route=""):
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={"route": route},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


@pytest.mark.parametrize("mode", list(ExecutionMode))
@pytest.mark.parametrize("route", ["/payment", "/account/delete", "/password"])
def test_destructive_routes_are_denied_in_every_mode(mode, route):
    action = AgentAction(tool="click", params={"ref": "confirm"})
    assert authorize(mode, action, policy(route)).verdict == "DENY"


def test_external_upload_tool_is_not_available():
    action = AgentAction(tool="upload", params={"file": "x"})
    assert authorize(ExecutionMode.SANDBOX, action, policy()).verdict == "DENY"
