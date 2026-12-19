"""Generate a standalone Playwright regression test from a verified finding.

The generated test encodes the *expected* behavior (the finding's observable
assertion) using the same numeric/path semantics as the Python verifier. It
records a structured measurement file when SENTINEL_MEASUREMENT_PATH is set so
comparison tooling can distinguish a real assertion violation from a missing
target, loading failure, or ambiguous value.

Navigation is origin-relative so the exact same test bytes can run against
different builds by changing only the Playwright baseURL. Output bytes are
canonical UTF-8 with LF line endings; the export digest is computed from those
exact bytes.
"""

import hashlib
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


def _not_evaluable_block(reason_expr: str, kind: str, target: str, expected: str) -> list[str]:
    return [
        "  if (" + reason_expr + ") {",
        "    const reason = " + reason_expr + ";",
        "    recordMeasurement({",
        "      assertion: SENTINEL_ASSERTION,",
        '      outcome: "NOT_EVALUABLE",',
        "      actual: null,",
        f"      expected: {_js(expected)},",
        f"      kind: {_js(kind)},",
        f"      target: {_js(target)},",
        "      reason,",
        "    });",
        "    throw new Error(`SENTINEL_NOT_EVALUABLE: ${reason}`);",
        "  }",
    ]


def _assertion_lines(assertion: dict) -> list[str]:
    kind = str(assertion.get("kind", ""))
    target = str(assertion.get("target", ""))
    expected = str(assertion.get("expected", ""))
    if kind == "URL_PATH_EQUALS":
        return [
            "  const rawUrl = page.url();",
            "  if (!rawUrl || rawUrl === \"about:blank\") {",
            "    const reason = \"page has no URL\";",
            "    recordMeasurement({",
            "      assertion: SENTINEL_ASSERTION,",
            '      outcome: "NOT_EVALUABLE",',
            "      actual: null,",
            f"      expected: {_js(expected)},",
            f"      kind: {_js(kind)},",
            f"      target: {_js(target)},",
            "      reason,",
            "    });",
            "    throw new Error(`SENTINEL_NOT_EVALUABLE: ${reason}`);",
            "  }",
            "  const actual = new URL(rawUrl).pathname || \"/\";",
            f"  const outcome = actual === {_js(expected)} ? \"MET\" : \"VIOLATED\";",
            "  recordMeasurement({",
            "    assertion: SENTINEL_ASSERTION,",
            "    outcome,",
            "    actual,",
            f"    expected: {_js(expected)},",
            f"    kind: {_js(kind)},",
            f"    target: {_js(target)},",
            "  });",
            "  expect(outcome, `SENTINEL_ASSERTION_${outcome}: "
            f"URL_PATH_EQUALS({_js(target)}) expected {_js(expected)} actual ${{actual}}`).toBe(\"MET\");",
        ]
    selector = _target_locator(target)
    if kind in {"ELEMENT_PRESENT", "ELEMENT_ABSENT"}:
        present = "targetCount > 0" if kind == "ELEMENT_PRESENT" else "targetCount === 0"
        lines = [
            "  const pageUrl = page.url();",
            "  const ready = Boolean(pageUrl && pageUrl !== \"about:blank\" && (await page.locator(\"body\").count()) === 1);",
            "  if (!ready) {",
            "    const reason = \"page is not ready\";",
            "    recordMeasurement({",
            "      assertion: SENTINEL_ASSERTION,",
            '      outcome: "NOT_EVALUABLE",',
            "      actual: null,",
            f"      expected: {_js(expected)},",
            f"      kind: {_js(kind)},",
            f"      target: {_js(target)},",
            "      reason,",
            "    });",
            "    throw new Error(`SENTINEL_NOT_EVALUABLE: ${reason}`);",
            "  }",
            f"  const target = {selector};",
            "  const targetCount = await target.count();",
            f"  const outcome = {present} ? \"MET\" : \"VIOLATED\";",
            "  recordMeasurement({",
            "    assertion: SENTINEL_ASSERTION,",
            "    outcome,",
            "    actual: targetCount > 0 ? \"present\" : \"absent\",",
            f"    expected: {_js(expected)},",
            f"    kind: {_js(kind)},",
            f"    target: {_js(target)},",
            "  });",
            "  expect(outcome, `SENTINEL_ASSERTION_${outcome}: "
            f"{kind}({_js(target)}) expected {_js(expected)} actual ${{outcome}}`).toBe(\"MET\");",
        ]
        return lines

    lines = [
        f"  const target = {selector};",
        "  const targetCount = await target.count();",
        "  if (targetCount !== 1) {",
        "    const reason = `expected exactly one target for " + _js(target) + "; found ${targetCount}`;",
        "    recordMeasurement({",
        "      assertion: SENTINEL_ASSERTION,",
        '      outcome: "NOT_EVALUABLE",',
        "      actual: null,",
        f"      expected: {_js(expected)},",
        f"      kind: {_js(kind)},",
        f"      target: {_js(target)},",
        "      reason,",
        "    });",
        "    throw new Error(`SENTINEL_NOT_EVALUABLE: ${reason}`);",
        "  }",
        "  const actual = (await target.evaluate((el) => ((el as HTMLElement).innerText || (el as HTMLInputElement).value || \"\").toString())).trim();",
    ]
    if kind == "TEXT_CONTAINS":
        lines.extend(
            [
                f"  const outcome = actual.includes({_js(expected)}) ? \"MET\" : \"VIOLATED\";",
                "  recordMeasurement({",
                "    assertion: SENTINEL_ASSERTION,",
                "    outcome,",
                "    actual,",
                f"    expected: {_js(expected)},",
                f"    kind: {_js(kind)},",
                f"    target: {_js(target)},",
                "  });",
                "  expect(outcome, `SENTINEL_ASSERTION_${outcome}: "
                f"TEXT_CONTAINS({_js(target)}) expected {_js(expected)} actual ${{actual}}`).toBe(\"MET\");",
            ]
        )
        return lines
    if kind == "NUMERIC_EQUALS":
        lines.extend(
            [
                f"  const expectedNumber = parseDecimal({_js(expected)});",
                "  const actualNumber = parseDecimal(actual);",
                "  if (expectedNumber === null || actualNumber === null) {",
                "    const reason = `ambiguous numeric value: expected=${JSON.stringify(expectedNumber)} actual=${JSON.stringify(actualNumber)} raw=${JSON.stringify(actual)}`;",
                "    recordMeasurement({",
                "      assertion: SENTINEL_ASSERTION,",
                '      outcome: "NOT_EVALUABLE",',
                "      actual,",
                f"      expected: {_js(expected)},",
                f"      kind: {_js(kind)},",
                f"      target: {_js(target)},",
                "      reason,",
                "    });",
                "    throw new Error(`SENTINEL_NOT_EVALUABLE: ${reason}`);",
                "  }",
                "  const outcome = actualNumber === expectedNumber ? \"MET\" : \"VIOLATED\";",
                "  recordMeasurement({",
                "    assertion: SENTINEL_ASSERTION,",
                "    outcome,",
                "    actual,",
                f"    expected: {_js(expected)},",
                f"    kind: {_js(kind)},",
                f"    target: {_js(target)},",
                "  });",
                "  expect(outcome, `SENTINEL_ASSERTION_${outcome}: "
                f"NUMERIC_EQUALS({_js(target)}) expected {_js(expected)} actual ${{actual}}`).toBe(\"MET\");",
            ]
        )
        return lines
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


def canonical_assertion(assertion: dict) -> dict:
    return {
        "kind": str(assertion.get("kind", "")),
        "target": str(assertion.get("target", "")),
        "expected": str(assertion.get("expected", "")),
    }


def render_regression_test(finding: dict, trace: list) -> str:
    validate_export_inputs(finding, trace)
    assertion = canonical_assertion(finding["assertion"])
    assertion_json = json.dumps(assertion, sort_keys=True, separators=(",", ":"))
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
        f"// SENTINEL_ASSERTION: {assertion_json}",
        "// Artifact bytes are UTF-8 with LF line endings; digest is SHA-256 of these exact bytes.",
        "",
        'import { test, expect } from "@playwright/test";',
        'import { writeFileSync } from "node:fs";',
        "",
        f"const SENTINEL_ASSERTION = {assertion_json};",
        "",
        "function parseDecimal(value: string | null | undefined): string | null {",
        "  if (value === null || value === undefined) return null;",
        "  const text = String(value).trim().replace(/,/g, \"\").replace(/[^0-9.\\-]/g, \"\");",
        "  if (!text || text === \"-\" || text === \".\" || text === \"-.\") return null;",
        "  const match = /^(-?)(\\d*)(?:\\.(\\d*))?$/.exec(text);",
        "  if (!match) return null;",
        "  if (!match[2] && !match[3]) return null;",
        "  const whole = (match[2] || \"0\").replace(/^0+(?=\\d)/, \"\");",
        "  const frac = (match[3] || \"\").replace(/0+$/, \"\");",
        "  if (whole === \"0\" && frac === \"\") return \"0\";",
        "  return match[1] + whole + (frac ? \".\" + frac : \"\");",
        "}",
        "",
        "function recordMeasurement(measurement: Record<string, unknown>) {",
        "  const path = process.env.SENTINEL_MEASUREMENT_PATH;",
        "  if (path) writeFileSync(path, JSON.stringify(measurement));",
        "  return measurement;",
        "}",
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


def artifact_bytes(code: str) -> bytes:
    return code.replace("\r\n", "\n").encode("utf-8")


def artifact_digest(code: str) -> str:
    return hashlib.sha256(artifact_bytes(code)).hexdigest()
