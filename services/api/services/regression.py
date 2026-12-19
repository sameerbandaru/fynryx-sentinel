"""Generate a standalone Playwright regression test from a verified finding.

The generated test encodes the *expected* behavior (the finding's observable
assertion). It fails on the defective build and passes once the defect is fixed.
Only actions that succeeded during discovery are present in the trace, so the
test is deterministic and independent of the original agent run.

Navigation is origin-relative so the exact same test bytes can run against
different builds by changing only the Playwright baseURL.
"""

import json
from urllib.parse import urlsplit

SUPPORTED_ASSERTION_KINDS = {
    "TEXT_CONTAINS",
    "NUMERIC_EQUALS",
    "ELEMENT_PRESENT",
    "ELEMENT_ABSENT",
    "URL_PATH_EQUALS",
}
ACTION_TOOLS = {
    "navigate",
    "click",
    "type",
    "select_option",
    "press_key",
    "back",
    "scroll",
    "wait_for",
}
OBSERVATION_TOOLS = {"snapshot", "extract", "screenshot", "assert", "finish"}


def _js(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def _comment(value: str) -> str:
    return " ".join(str(value or "").split())


def _relative_url(url: str) -> str:
    if not url:
        return "/"
    parsed = urlsplit(url)
    if not parsed.scheme and not parsed.netloc:
        return url if url.startswith("/") else "/" + url
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    return path


def _locator(step: dict) -> str:
    params = step.get("params") or {}
    locator = step.get("locator") or {}
    strategy = locator.get("strategy")
    if strategy == "test_id":
        return f"page.getByTestId({_js(locator.get('test_id', ''))})"
    if strategy == "role_name":
        role = locator.get("role") or "button"
        name = locator.get("name") or params.get("ref", "")
        return f"page.getByRole({_js(role)}, {{ name: {_js(name)}, exact: true }})"
    if strategy == "css_fingerprint":
        return f"page.locator({_js(locator.get('css', ''))})"
    ref = params.get("ref", "")
    role = "combobox" if step.get("tool") == "select_option" else "button"
    return f"page.getByRole({_js(role)}, {{ name: {_js(ref)}, exact: true }})"


def _target_locator(target: str) -> str:
    if target.startswith(("#", ".", "[")) or target == "body":
        return f"page.locator({_js(target)})"
    return f"page.getByTestId({_js(target)})"


def _step_line(step: dict) -> str | None:
    tool = step.get("tool")
    params = step.get("params") or {}
    if tool == "navigate":
        return f"  await page.goto({_js(_relative_url(str(params.get('url', ''))))});"
    if tool == "click":
        return f"  await {_locator(step)}.click();"
    if tool == "type":
        locator = _locator(step)
        lines = [f"  await {locator}.fill({_js(params.get('text', ''))});"]
        if params.get("submit"):
            lines.append(f"  await {locator}.press(\"Enter\");")
        return "\n".join(lines)
    if tool == "select_option":
        return f"  await {_locator(step)}.selectOption({_js(str(params.get('value', '')))});"
    if tool == "press_key":
        return f"  await page.keyboard.press({_js(str(params.get('key', 'Enter')))});"
    if tool == "back":
        return "  await page.goBack();"
    if tool == "scroll":
        amount = int(params.get("amount", 300))
        delta = amount if params.get("direction", "down") == "down" else -amount
        return f"  await page.mouse.wheel(0, {delta});"
    if tool == "wait_for":
        timeout = min(int(params.get("timeout_ms", 1000)), 5000)
        return f"  await page.waitForTimeout({timeout});"
    return None


def _assertion_lines(assertion: dict) -> list[str]:
    kind = str(assertion.get("kind", ""))
    target = str(assertion.get("target", ""))
    expected = assertion.get("expected", "")
    selector = _target_locator(target)
    if kind == "TEXT_CONTAINS":
        return [f"  await expect({selector}).toContainText({_js(str(expected))});"]
    if kind == "NUMERIC_EQUALS":
        return [f"  await expect({selector}).toHaveText({_js(str(expected))});"]
    if kind == "ELEMENT_PRESENT":
        return [f"  await expect({selector}).toBeVisible();"]
    if kind == "ELEMENT_ABSENT":
        return [f"  await expect({selector}).toHaveCount(0);"]
    if kind == "URL_PATH_EQUALS":
        return [f"  await expect(page).toHaveURL({_js(str(expected))});"]
    raise ValueError(f"unsupported assertion kind for regression export: {kind}")


def validate_export_inputs(finding: dict, trace: list) -> None:
    if not isinstance(trace, list) or not trace:
        raise ValueError("trace is missing or empty")
    actionable = 0
    for index, step in enumerate(trace):
        if not isinstance(step, dict):
            raise ValueError(f"trace step {index} is not an object")
        tool = step.get("tool")
        if tool in ACTION_TOOLS:
            actionable += 1
        elif tool not in OBSERVATION_TOOLS:
            raise ValueError(f"trace step {index} uses unsupported action {tool!r}")
    if actionable == 0:
        raise ValueError("trace has no executable action steps")
    assertion = finding.get("assertion")
    if not isinstance(assertion, dict):
        raise ValueError("finding has no assertion")
    kind = str(assertion.get("kind", ""))
    if kind not in SUPPORTED_ASSERTION_KINDS:
        raise ValueError(f"unsupported assertion kind: {kind}")
    if not str(assertion.get("target", "")).strip():
        raise ValueError("assertion target is missing")
    if not str(assertion.get("expected", "")).strip():
        raise ValueError("assertion expected value is missing")


def render_regression_test(finding: dict, trace: list) -> str:
    validate_export_inputs(finding, trace)
    lines = [
        "// Generated by Fynryx Sentinel from a verified finding.",
        f"// Finding: {finding.get('id', '')}",
        f"// Run: {finding.get('run_id', '')}",
        f"// Verification: {finding.get('verification_status', '')} "
        f"({finding.get('evidence_completeness', '')} evidence)",
        f"// Expectation: {finding.get('expectation_status', 'UNREVIEWED')}",
        f"// Expected behavior: {_comment(finding.get('expected', ''))}",
        f"// Observed defect: {_comment(finding.get('actual', ''))}",
        "// This test asserts the expected behavior: it fails on the defective build",
        "// and passes once the defect is fixed. Navigation is origin-relative; set",
        "// Playwright baseURL to the build under test.",
        "",
        'import { test, expect } from "@playwright/test";',
        "",
        f"test({_js(finding.get('title', 'Sentinel verified defect'))}, async ({{ page }}) => {{",
    ]
    for step in trace:
        line = _step_line(step)
        if line:
            lines.append(line)
    lines.extend(_assertion_lines(finding["assertion"]))
    lines.extend(["})", ""])
    return "\n".join(lines)
