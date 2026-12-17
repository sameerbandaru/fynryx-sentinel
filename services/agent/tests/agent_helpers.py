"""Shared factories for agent tests, imported by unique module name.

Test modules must not import helpers from ``conftest`` by name: every test
directory has a ``conftest.py`` and a full-suite run imports them all into
``sys.modules`` as ``conftest``, so the last one loaded shadows the rest.
"""

from fynryx_contracts import (
    ActionStep,
    AgentAction,
    FindingCandidate,
    FindingCategory,
    InferenceRequest,
    JourneyTrace,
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
