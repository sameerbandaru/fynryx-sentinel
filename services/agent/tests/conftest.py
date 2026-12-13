from fynryx_contracts import AgentAction, RunPolicySnapshot


def policy_snapshot():
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def click(ref):
    return AgentAction(tool="click", params={"ref": ref})
