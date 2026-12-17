"""Shared factories for agent tests, imported by unique module name.

Test modules must not import helpers from ``conftest`` by name: every test
directory has a ``conftest.py`` and a full-suite run imports them all into
``sys.modules`` as ``conftest``, so the last one loaded shadows the rest.
"""

import json

from fynryx_contracts import (
    ActionStep,
    AgentAction,
    FindingCandidate,
    FindingCategory,
    InferenceRequest,
    InferenceResponse,
    InferenceUsage,
    JourneyTrace,
    ObservableAssertion,
    ProviderCapabilities,
    RunPolicySnapshot,
)


class ScriptedProvider:
    """Deterministic provider that returns scripted tool calls per role."""

    def __init__(self, scripts):
        self._scripts = {role: list(steps) for role, steps in scripts.items()}
        self.calls = 0

    def capabilities(self):
        return ProviderCapabilities(
            tool_calling=True,
            structured_output=True,
            vision=False,
            max_context=128000,
        )

    def model_for(self, role: str) -> str:
        return f"scripted-{role}"

    def complete(self, request):
        self.calls += 1
        role = request.model.split("scripted-", 1)[-1]
        steps = self._scripts[role]
        if not steps:
            return InferenceResponse(
                content="{}", usage=InferenceUsage(input_tokens=1, output_tokens=1)
            )
        tool, params = steps.pop(0)
        return InferenceResponse(
            content="",
            tool_calls=[
                {"function": {"name": tool, "arguments": json.dumps(params)}}
            ],
            usage=InferenceUsage(input_tokens=1, output_tokens=1),
        )

    def estimate_max_cost(self, request) -> int:
        return 100

    def price_usage(self, usage: InferenceUsage) -> int:
        return usage.input_tokens + usage.output_tokens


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


def policy(allow=None):
    return RunPolicySnapshot(
        authorized_domains=allow or ["allowed.example", "rebind.example"],
        mode="OBSERVE",
        budget={},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def req(with_image=False, max_output_tokens=100):
    return InferenceRequest(
        messages=[{"role": "user", "content": "hi"}],
        model="fake",
        max_output_tokens=max_output_tokens,
        images=["data:image/png;base64,AAAA"] if with_image else [],
    )


def trace_to(page, path):
    return JourneyTrace(
        steps=[
            ActionStep(
                tool="navigate",
                params={"path": path},
                locator={"strategy": "role_name", "role": "button", "name": "x"},
                preconditions={"url_pattern": path},
            )
        ],
        routes=[path],
    )


def assertion(target, expected):
    return ObservableAssertion(kind="TEXT_CONTAINS", target=target, expected=expected)


def step_with_precondition(name):
    return ActionStep(
        tool="click",
        params={"ref": name},
        locator={"strategy": "role_name", "role": "button", "name": "Missing"},
        preconditions={"url_pattern": "/search", "element_present": name},
    )


def trace(route):
    return JourneyTrace(steps=[], routes=[route])


def candidate(route, target, expected, actual):
    return FindingCandidate(
        category=FindingCategory.FUNCTIONAL,
        title=f"{target} is wrong",
        expected=expected,
        actual=actual,
        assertion=ObservableAssertion(kind="TEXT_CONTAINS", target=target, expected=expected),
        trace=[],
        routes=[route],
        failure_signature=f"{target}:{expected}:{actual}",
    )
