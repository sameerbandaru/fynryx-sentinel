"""Run one unchanged generated Playwright test against a candidate and reference build.

The same canonical bytes and the same test file SHA-256 are used for both builds;
only the Playwright baseURL changes. Each build is executed twice by default (no
retries). A result counts as an assertion failure only when the structured
measurement written by the generated test matches the exact generated assertion
and reports VIOLATED. Missing targets, loading failures, unrelated assertions,
mixed test results, process errors and ambiguous numeric values are inconclusive.

Usage:
    python scripts/compare_builds.py --test sentinel-finding.spec.ts \
        --candidate http://localhost:3011 --reference http://localhost:3012 \
        --out comparison.json
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "apps" / "web"
ASSERTION_MARKER = "// SENTINEL_ASSERTION: "


def canonical_test_bytes(raw: bytes) -> bytes:
    """Canonical artifact bytes: UTF-8 text with LF line endings."""
    return raw.replace(b"\r\n", b"\n")


def extract_assertion(text: str) -> dict | None:
    markers = [
        line[len(ASSERTION_MARKER) :].strip()
        for line in text.splitlines()
        if line.startswith(ASSERTION_MARKER)
    ]
    if len(markers) != 1:
        return None
    try:
        data = json.loads(markers[0])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    assertion = {
        "kind": str(data.get("kind", "")),
        "target": str(data.get("target", "")),
        "expected": str(data.get("expected", "")),
    }
    if not all(assertion.values()):
        return None
    return assertion


def _parse_json_output(stdout: str):
    text = stdout.strip()
    start = text.find("{")
    while start != -1:
        try:
            return json.loads(text[start:])
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
    return None


def _collect_results(suites, out):
    for suite in suites or []:
        for spec in suite.get("specs", []) or []:
            for test in spec.get("tests", []) or []:
                for result in test.get("results", []) or []:
                    out.append((spec.get("title"), result))
        _collect_results(suite.get("suites"), out)


def _summarize_report(report: dict | None) -> dict:
    if not isinstance(report, dict):
        return {"status": "error", "error": "could not parse Playwright JSON output"}
    collected = []
    _collect_results(report.get("suites"), collected)
    if len(collected) != 1:
        return {
            "status": "error",
            "error": f"expected exactly 1 test result per attempt, got {len(collected)}",
        }
    title, result = collected[0]
    errors = result.get("errors", []) or []
    message = " ".join(
        str(err.get("message") or err.get("value") or "") for err in errors
    ).strip()
    raw_status = result.get("status")
    summary = {
        "test_title": title,
        "raw_status": raw_status,
        "duration_ms": result.get("duration"),
    }
    if raw_status == "passed":
        summary["status"] = "raw_passed"
        return summary
    if raw_status in {"failed", "timedOut", "interrupted"}:
        summary["status"] = "raw_failed"
        summary["error"] = message[:1200]
        return summary
    summary["status"] = "error"
    summary["error"] = f"unexpected Playwright test status: {raw_status!r}"
    return summary


def _validate_measurement(measurement, assertion: dict, raw_status: str, returncode: int):
    if not isinstance(measurement, dict):
        return {
            "status": "execution_error",
            "error": "structured measurement missing or invalid",
        }
    for key in ("kind", "target", "expected"):
        if str(measurement.get(key, "")) != assertion[key]:
            return {
                "status": "execution_error",
                "error": (
                    f"measurement {key} {measurement.get(key)!r} does not match "
                    f"generated assertion {assertion[key]!r}"
                ),
                "measurement": measurement,
            }
    outcome = measurement.get("outcome")
    if outcome not in {"MET", "VIOLATED", "NOT_EVALUABLE"}:
        return {
            "status": "execution_error",
            "error": f"unknown measurement outcome: {outcome!r}",
            "measurement": measurement,
        }
    if raw_status == "passed":
        if returncode != 0:
            return {
                "status": "execution_error",
                "error": f"process returned {returncode} despite passed result",
                "measurement": measurement,
            }
        if outcome != "MET":
            return {
                "status": "execution_error",
                "error": f"test passed but measurement outcome is {outcome}",
                "measurement": measurement,
            }
        return {"status": "passed", "measurement": measurement}
    if raw_status in {"failed", "timedOut", "interrupted"}:
        if returncode == 0:
            return {
                "status": "execution_error",
                "error": "process returned 0 despite failed result",
                "measurement": measurement,
            }
        if outcome == "VIOLATED":
            return {"status": "assertion_failed", "measurement": measurement}
        reason = measurement.get("reason") or "assertion could not be evaluated"
        return {
            "status": "execution_error",
            "error": f"NOT_EVALUABLE: {reason}",
            "measurement": measurement,
        }
    return {
        "status": "execution_error",
        "error": "no valid test result",
        "measurement": measurement,
    }


def classify_attempt(candidate: dict, reference: dict) -> str:
    c = candidate.get("status")
    r = reference.get("status")
    if c not in {"passed", "assertion_failed"} or r not in {"passed", "assertion_failed"}:
        return "INCONCLUSIVE"
    if c == "assertion_failed" and r == "passed":
        return "REGRESSION"
    if c == "passed" and r == "assertion_failed":
        return "FIX_VERIFIED"
    if c == "assertion_failed" and r == "assertion_failed":
        return "BOTH_FAIL"
    if c == "passed" and r == "passed":
        return "BOTH_PASS"
    return "INCONCLUSIVE"


def classify_comparison(candidate_runs: list[dict], reference_runs: list[dict]) -> str:
    if not candidate_runs or not reference_runs:
        return "INCONCLUSIVE"
    if len(candidate_runs) != len(reference_runs):
        return "INCONCLUSIVE"
    decisions = [
        classify_attempt(c, r)
        for c, r in zip(candidate_runs, reference_runs, strict=False)
    ]
    if len(set(decisions)) == 1:
        return decisions[0]
    return "INCONCLUSIVE"


def _run_playwright(test_file: Path, base_url: str, work_dir: Path, assertion: dict) -> dict:
    config = work_dir / "playwright.config.cjs"
    config.write_text(
        "const { defineConfig } = require('@playwright/test');\n"
        "module.exports = defineConfig({\n"
        f"  testDir: {json.dumps(str(work_dir))},\n"
        "  timeout: 30000,\n"
        "  retries: 0,\n"
        "  use: { baseURL: process.env.SENTINEL_BASE_URL, headless: true },\n"
        "});\n",
        encoding="utf-8",
    )
    measurement_path = work_dir / f"measurement-{uuid.uuid4().hex}.json"
    if measurement_path.exists():
        measurement_path.unlink()
    env = dict(os.environ)
    env["SENTINEL_BASE_URL"] = base_url
    env["SENTINEL_MEASUREMENT_PATH"] = str(measurement_path)
    command = [
        "npx",
        "--no-install",
        "playwright",
        "test",
        "--config",
        str(config),
        "--reporter=json",
    ]
    if os.name == "nt":
        command = ["cmd", "/c", *command]
    try:
        proc = subprocess.run(
            command,
            cwd=str(WEB_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": "Playwright process timed out", "returncode": None}
    except Exception as exc:
        return {
            "status": "error",
            "error": f"Playwright process error: {type(exc).__name__}: {exc}",
            "returncode": None,
        }
    report = _parse_json_output(proc.stdout)
    summary = _summarize_report(report)
    summary["returncode"] = proc.returncode
    if summary.get("status") not in {"raw_passed", "raw_failed"}:
        return summary
    measurement = None
    if measurement_path.exists():
        try:
            measurement = json.loads(measurement_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return {
                "status": "execution_error",
                "error": f"measurement file unreadable: {type(exc).__name__}: {exc}",
                "returncode": proc.returncode,
                "raw_status": summary.get("raw_status"),
            }
    validated = _validate_measurement(
        measurement,
        assertion,
        summary.get("raw_status"),
        proc.returncode,
    )
    validated.update(
        {
            "raw_status": summary.get("raw_status"),
            "duration_ms": summary.get("duration_ms"),
            "test_title": summary.get("test_title"),
            "returncode": proc.returncode,
        }
    )
    if "error" not in validated and summary.get("error"):
        validated["error"] = summary["error"]
    return validated


def compare(test_file: str, candidate: str, reference: str, attempts: int = 2) -> dict:
    source = Path(test_file).resolve()
    if not source.is_file():
        raise ValueError(f"test file not found: {test_file}")
    raw_bytes = source.read_bytes()
    canonical = canonical_test_bytes(raw_bytes)
    digest = hashlib.sha256(canonical).hexdigest()
    source_digest = hashlib.sha256(raw_bytes).hexdigest()
    try:
        text = canonical.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("test file is not valid UTF-8") from exc
    assertion = extract_assertion(text)
    base_result = {
        "test_file": str(source),
        "test_sha256": digest,
        "source_file_sha256": source_digest,
        "line_endings_normalized": raw_bytes != canonical,
        "candidate_url": candidate,
        "reference_url": reference,
        "attempts": max(1, attempts),
    }
    if assertion is None:
        return {
            **base_result,
            "assertion": None,
            "file_unchanged": False,
            "candidate_runs": [],
            "reference_runs": [],
            "decision": "INCONCLUSIVE",
            "error": "generated assertion marker missing or invalid",
        }
    work_dir = WEB_DIR / f".sentinel-compare-{uuid.uuid4().hex[:12]}"
    work_dir.mkdir(parents=True)
    try:
        copied = work_dir / source.name
        copied.write_bytes(canonical)
        candidate_runs = []
        reference_runs = []
        for _ in range(max(1, attempts)):
            candidate_runs.append(_run_playwright(copied, candidate, work_dir, assertion))
            reference_runs.append(_run_playwright(copied, reference, work_dir, assertion))
        unchanged = hashlib.sha256(copied.read_bytes()).hexdigest() == digest
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    decision = classify_comparison(candidate_runs, reference_runs)
    if not unchanged:
        decision = "INCONCLUSIVE"
    return {
        **base_result,
        "assertion": assertion,
        "file_unchanged": unchanged,
        "candidate_runs": candidate_runs,
        "reference_runs": reference_runs,
        "decision": decision,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare one Playwright test on two builds")
    parser.add_argument("--test", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--attempts", type=int, default=2)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    try:
        result = compare(args.test, args.candidate, args.reference, args.attempts)
    except Exception as exc:
        print(f"comparison failed: {exc}", file=sys.stderr)
        return 2
    text = json.dumps(result, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text)
    print(f"decision: {result['decision']} sha256={result['test_sha256']}")
    if result["decision"] in {"REGRESSION", "FIX_VERIFIED"}:
        return 0
    if result["decision"] in {"BOTH_FAIL", "BOTH_PASS"}:
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
