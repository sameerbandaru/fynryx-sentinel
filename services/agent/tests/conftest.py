import pytest
from fynryx_contracts import AgentAction, InferenceRequest, RunPolicySnapshot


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


def req(with_image=False, max_output_tokens=100):
    return InferenceRequest(
        messages=[{"role": "user", "content": "hi"}],
        model="fake",
        max_output_tokens=max_output_tokens,
        images=["data:image/png;base64,AAAA"] if with_image else [],
    )


class BudgetSpy:
    def __init__(self):
        self.reserved = 0

    def reserve(self):
        self.reserved += 1


@pytest.fixture
def budget_spy():
    return BudgetSpy()


@pytest.fixture
def fake_provider(budget_spy):
    from inference.fake import FakeProvider

    provider = FakeProvider()
    provider.budget_spy = budget_spy
    return provider
