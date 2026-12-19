import hashlib
import json

from fynryx_contracts import ActionStep

from browser.locators import LocatorError, resolve_locator


def _default_role(tool: str) -> str:
    if tool == "select_option":
        return "combobox"
    if tool == "type":
        return "textbox"
    return "button"


def record_step(action, before_state, resolved_locator=None):
    preconditions = {
        "url_pattern": before_state.get("url", ""),
        "element_present": before_state.get("element_present"),
    }
    state_ref = hashlib.sha256(
        json.dumps(before_state, sort_keys=True, default=str).encode()
    ).hexdigest()
    locator = resolved_locator or action.params.get("locator") or {
        "strategy": "role_name",
        "role": action.params.get("role", _default_role(action.tool)),
        "name": action.params.get("name", action.params.get("ref", "")),
    }
    return ActionStep(
        tool=action.tool,
        params=action.params,
        locator=locator,
        preconditions=preconditions,
        state_ref=state_ref,
    )


def replay_step(page, step, fresh_context=False):
    preconditions = step.preconditions or {}
    required = preconditions.get("element_present")
    if required and not page.has_element(required):
        return "EXECUTION_FAILED"
    locator = step.locator.model_dump() if hasattr(step.locator, "model_dump") else step.locator
    try:
        resolve_locator(page, locator)
    except (LocatorError, KeyError):
        return "EXECUTION_FAILED"
    return "REPLAYED"
