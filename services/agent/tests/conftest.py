import json

import pytest
from browser.interface import PageState
from fynryx_contracts import (
    AgentAction,
    ExecutionMode,
    InferenceRequest,
    InferenceResponse,
    InferenceUsage,
    ObservableAssertion,
    RunPolicySnapshot,
)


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


def action(tool, **params):
    assertion = params.pop("assertion", None)
    return AgentAction(tool=tool, params=params, assertion=assertion)


def snapshot(route=None):
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={"read_only_routes": ["/search", "/results"], "route": route},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def read_only():
    return ObservableAssertion(kind="TEXT_CONTAINS", target="#x", expected="y")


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


class ScriptedProvider:
    def __init__(self):
        self._tool = "snapshot"
        self._params = {}

    def always(self, tool, **params):
        self._tool = tool
        self._params = params

    def complete(self, prompt):
        return InferenceResponse(
            content="",
            tool_calls=[
                {
                    "function": {
                        "name": self._tool,
                        "arguments": json.dumps(self._params),
                    }
                }
            ],
            usage=InferenceUsage(input_tokens=1, output_tokens=1),
        )


class FakeLimits:
    max_actions = 100
    max_depth = 10


class FakeBudget:
    def reserve_for_next_call(self):
        return True


class FakeCtx:
    def __init__(self):
        self.limits = FakeLimits()
        self.provider = ScriptedProvider()
        self.executed_actions = 0
        self.cancel_after = None
        self.budget = FakeBudget()
        self.mode = ExecutionMode.SAFE_TEST
        self.policy = snapshot()
        self.tools = []

    def cancelled(self):
        return self.cancel_after is not None and self.executed_actions >= self.cancel_after

    def observe(self):
        return PageState(url="/search", dom={"page": "search"})

    def prompt(self, obs, tools):
        return None

    def execute(self, action):
        self.executed_actions += 1

    def observe_denial(self, reason):
        pass


@pytest.fixture
def fake_ctx():
    return FakeCtx()
