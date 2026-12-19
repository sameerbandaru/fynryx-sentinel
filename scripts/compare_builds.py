"""Run one unchanged Playwright test file against a candidate and reference build.

The same bytes and the same test file SHA-256 are used for both builds; only the
Playwright baseURL changes. Each build is executed twice by default (no retries).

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
ASSERTION_MARKERS = (
    "toHaveText",
    "toContainText",
    "toBeVisible",
    "toHaveCount",
    "Expected",
    "expect(",
    "expect.",
)


def _parse_json_output(stdout: str):
    text = stdout.strip()
    start = text.find("{")
    while start != -1:
        try:
            return json.loads(text[start:])
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
    return None


def _summarize_report(report: dict | None) -> dict:
    if not report:
        return {"status": "error", "error": "could not parse Playwright JSON output"}
    results = []
    for suite in report.get("suites", []) or []:
        for spec in suite.get("specs", []) or []:
            for test in spec.get("tests", []) or []:
                for result in test.get("results", []) or []:
                    status = result.get("status")
                    errors = result.get("errors", []) or []
                    message = " ".join(
                        str(err.get("message") or err.get("value") or "")
                        for err in errors
                    ).strip()
                    if status == "passed":
                        results.append({"status": "passed", "duration_ms": result.get("duration")})
                    else:
                        kind = (
                            "assertion_failed"
                            if any(marker in message for marker in ASSERTION_MARKERS)
                            else "execution_error"
                        )
                        results.append(
                            {
                                "status": kind,
                                "duration_ms": result.get("duration"),
                                "error": message[:1200],
                            }
                        )
    if not results:
        return {"status": "error", "error": "no test results found in Playwright output"}
    if any(r["status"] == "passed" for r in results):
        return {"status": "passed", "results": results}
    if any(r["status"] == "assertion_failed" for r in results):
        return {"status": "assertion_failed", "results": results}
    return {"status": "execution_error", "results": results}


def classify_attempt(candidate: dict, reference: dict) -> str:
    c = candidate.get("status")
    r = reference.get("status")
    if c in {"error", "execution_error"} or r in {"error", "execution_error"}:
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
    decisions = [
        classify_attempt(c, r)
        for c, r in zip(candidate_runs, reference_runs, strict=False)
    ]
    if len(set(decisions)) == 1 and len(candidate_runs) == len(reference_runs):
        return decisions[0]
    return "INCONCLUSIVE"


def _run_playwright(test_file: Path, base_url: str, work_dir: Path) -> dict:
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
    env = dict(os.environ)
    env["SENTINEL_BASE_URL"] = base_url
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
    proc = subprocess.run(
        command,
        cwd=str(WEB_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    report = _parse_json_output(proc.stdout)
    summary = _summarize_report(report)
    summary["returncode"] = proc.returncode
    return summary


def compare(test_file: str, candidate: str, reference: str, attempts: int = 2) -> dict:
    source = Path(test_file).resolve()
    if not source.is_file():
        raise ValueError(f"test file not found: {test_file}")
    test_bytes = source.read_bytes()
    digest = hashlib.sha256(test_bytes).hexdigest()
    work_dir = WEB_DIR / f".sentinel-compare-{uuid.uuid4().hex[:12]}"
    work_dir.mkdir(parents=True)
    try:
        copied = work_dir / source.name
        copied.write_bytes(test_bytes)
        candidate_runs = []
        reference_runs = []
        for _ in range(max(1, attempts)):
            candidate_runs.append(_run_playwright(copied, candidate, work_dir))
            reference_runs.append(_run_playwright(copied, reference, work_dir))
        unchanged = hashlib.sha256(copied.read_bytes()).hexdigest() == digest
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    decision = classify_comparison(candidate_runs, reference_runs)
    if not unchanged:
        decision = "INCONCLUSIVE"
    return {
        "test_file": str(source),
        "test_sha256": digest,
        "file_unchanged": unchanged,
        "candidate_url": candidate,
        "reference_url": reference,
        "attempts": max(1, attempts),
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
