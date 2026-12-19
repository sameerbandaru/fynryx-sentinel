import re
from dataclasses import dataclass

from fynryx_contracts import ExecutionMode


@dataclass(frozen=True)
class Decision:
    verdict: str
    reason: str


TOOL_NAMES = {
    "navigate",
    "snapshot",
    "extract",
    "scroll",
    "wait_for",
    "assert",
    "screenshot",
    "finish",
    "click",
    "type",
    "select_option",
    "press_key",
    "back",
}

TOOL_ALLOWLIST = {
    ExecutionMode.OBSERVE: {
        "navigate",
        "snapshot",
        "extract",
        "scroll",
        "wait_for",
        "assert",
        "screenshot",
        "finish",
        "back",
    },
    ExecutionMode.SAFE_TEST: {
        "navigate",
        "snapshot",
        "extract",
        "scroll",
        "wait_for",
        "assert",
        "screenshot",
        "finish",
        "click",
        "type",
        "select_option",
        "press_key",
        "back",
    },
    ExecutionMode.SANDBOX: set(TOOL_NAMES),
}

DENY_ROUTE_PATTERNS = [
    r"/payment(/|$)",
    r"/checkout/confirm",
    r"/account/delete",
    r"/password",
    r"/api/.*(delete|destroy|remove)",
    r"/logout-all",
]


def _is_denied_route(url: str) -> bool:
    return any(re.search(pattern, url, re.I) for pattern in DENY_ROUTE_PATTERNS)


def is_known_read_only(url: str, policy) -> bool:
    budget = policy.budget or {}
    return url in budget.get("read_only_routes", [])


def authorize(mode, action, policy):
    if action.tool not in TOOL_ALLOWLIST[mode]:
        return Decision("DENY", f"tool {action.tool} not allowed in {mode}")

    url = action.params.get("url", "")
    current_route = (policy.budget or {}).get("route") or ""
    if _is_denied_route(url) or _is_denied_route(current_route):
        return Decision("DENY", "destructive route")

    if mode is ExecutionMode.OBSERVE and action.tool == "navigate":
        if not is_known_read_only(url, policy):
            return Decision("DENY", "unknown navigation fails closed in Observe")

    return Decision("ALLOW", "ok")
