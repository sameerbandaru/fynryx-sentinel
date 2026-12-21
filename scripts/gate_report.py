"""Release gate for Sentinel reports.

Exit codes:
  0  all required checks ran and no validated blocker was found
  1  a validated, release-eligible defect blocks the release
  2  no trustworthy decision (invalid input, incomplete run/coverage, mismatch,
     or inconsistent evidence)

Invalid input or incomplete required checks take precedence over blockers and
still list known issues.
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "runtime"))

from sentinel_runtime.comparisons import validate_comparison  # noqa: E402

REQUIRED_ROLES = {"EXPLORER", "FUNCTIONAL"}
REQUIRED_FINDING_FIELDS = {
    "id",
    "title",
    "verification_status",
    "evidence_completeness",
    "release_eligible",
    "expectation_status",
}


def load_report(source: str) -> dict:
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=30) as response:
            return json.loads(response.read().decode())
    return json.loads(Path(source).read_text(encoding="utf-8"))


def _validated_blockers(report: dict) -> list[dict]:
    blockers = []
    for finding in report.get("findings") or []:
        if not isinstance(finding, dict):
            continue
        if (
            finding.get("release_eligible") is True
            and finding.get("verification_status") == "CONFIRMED"
            and finding.get("evidence_completeness") == "COMPLETE"
            and finding.get("expectation_status") == "VALIDATED"
        ):
            blockers.append(finding)
    return blockers


def _validate(report: dict, expect_target: str | None, expect_build: str | None) -> list[str]:
    problems = []
    if not isinstance(report, dict):
        return ["report must be a JSON object"]
    for key in ("run_id", "state", "findings", "executions", "target_url"):
        if key not in report:
            problems.append(f"missing required report field: {key}")
    if not isinstance(report.get("findings"), list):
        problems.append("findings must be a list")
        findings = []
    else:
        findings = report["findings"]
    if not isinstance(report.get("executions"), list):
        problems.append("executions must be a list")
        executions = []
    else:
        executions = report["executions"]
    if report.get("state") != "COMPLETED":
        problems.append(f"run is not COMPLETED (state={report.get('state')!r})")
    if report.get("partial"):
        problems.append("run is marked partial")
    if report.get("termination_reason"):
        problems.append(
            f"run has termination reason {report.get('termination_reason')!r}"
        )
    if not str(report.get("target_url") or "").strip():
        problems.append("report has no target_url / build identity")
    if expect_target and report.get("target_url") != expect_target:
        problems.append(
            f"target mismatch: report={report.get('target_url')!r} expected={expect_target!r}"
        )
    if expect_build:
        actual_build = report.get("build") or report.get("build_id") or ""
        if actual_build != expect_build:
            problems.append(
                f"build mismatch: report={actual_build!r} expected={expect_build!r}"
            )
    roles = {item.get("role") for item in executions if isinstance(item, dict)}
    missing_roles = sorted(REQUIRED_ROLES - roles)
    if missing_roles:
        problems.append(f"required coverage missing: {', '.join(missing_roles)}")
    for execution in executions:
        if not isinstance(execution, dict):
            problems.append("execution entry is not an object")
            continue
        if execution.get("state") != "COMPLETED":
            problems.append(
                f"required execution {execution.get('role')!r} not COMPLETED "
                f"(state={execution.get('state')!r})"
            )
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            problems.append(f"finding {index} is not an object")
            continue
        missing = sorted(REQUIRED_FINDING_FIELDS - set(finding))
        if missing:
            problems.append(
                f"finding {index} missing fields: {', '.join(missing)}"
            )
        if (
            finding.get("release_eligible") is True
            and finding.get("expectation_status") != "VALIDATED"
        ):
            problems.append(
                f"finding {finding.get('id', index)} claims release eligibility "
                "without a validated expectation"
            )
    return problems


def evaluate_gate(
    report: dict,
    *,
    comparison: dict | None = None,
    expect_target: str | None = None,
    expect_build: str | None = None,
    require_comparison: bool = False,
) -> dict:
    """Evaluate a report and optional comparison into a release decision."""
    if not isinstance(report, dict):
        return {
            "exit_code": 2,
            "problems": ["invalid report: expected a JSON object"],
            "blockers": [],
            "comparison_result": None,
            "comparison_required_missing": False,
        }
    if require_comparison and comparison is None:
        return {
            "exit_code": 2,
            "problems": ["required versioned comparison is missing"],
            "blockers": _validated_blockers(report),
            "comparison_result": None,
            "comparison_required_missing": True,
        }
    problems = _validate(report, expect_target, expect_build)
    blockers = _validated_blockers(report)
    comparison_result = None
    if comparison is not None:
        comparison_result = validate_comparison(comparison, expect_build=expect_build)
        problems.extend(comparison_result["problems"])
        blockers.extend(comparison_result["blockers"])
    exit_code = 2 if problems else (1 if blockers else 0)
    return {
        "exit_code": exit_code,
        "problems": problems,
        "blockers": blockers,
        "comparison_result": comparison_result,
        "comparison_required_missing": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sentinel CI release gate")
    parser.add_argument("report", help="report JSON file or URL")
    parser.add_argument("--expect-target", default=None)
    parser.add_argument("--expect-build", default=None)
    parser.add_argument("--comparison", default=None, help="linked comparison JSON file")
    parser.add_argument(
        "--require-comparison",
        action="store_true",
        help="fail with exit 2 unless a valid versioned comparison is supplied",
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    try:
        report = load_report(args.report)
    except Exception as exc:
        print(f"failed to load report: {exc}", file=sys.stderr)
        return 2
    if not isinstance(report, dict):
        print("invalid report: expected a JSON object", file=sys.stderr)
        return 2
    comparison = None
    if args.comparison:
        try:
            comparison = load_report(args.comparison)
        except Exception as exc:
            print(f"failed to load comparison: {exc}", file=sys.stderr)
            return 2
    elif isinstance(report.get("comparison"), dict):
        comparison = report["comparison"]
    result = evaluate_gate(
        report,
        comparison=comparison,
        expect_target=args.expect_target,
        expect_build=args.expect_build,
        require_comparison=args.require_comparison,
    )
    problems = result["problems"]
    blockers = result["blockers"]
    comparison_result = result["comparison_result"]
    if result["comparison_required_missing"]:
        print(
            "  NO-TRUSTWORTHY-DECISION: required versioned comparison is missing"
        )
        return 2
    findings = report.get("findings") or []
    print(
        f"Sentinel gate: run={report.get('run_id', '')} state={report.get('state', '')} "
        f"findings={len(findings)} verified={len(blockers)}"
    )
    if comparison_result is not None:
        print(
            "  comparison: "
            f"decision={comparison_result['decision']} "
            f"cases={json.dumps(comparison_result['cases'], sort_keys=True)}"
        )
    for finding in blockers:
        if "case_id" in finding:
            print(
                f"  BLOCK [case] {finding.get('title', '')} "
                f"(case={finding.get('case_id', '')})"
            )
        else:
            print(
                f"  BLOCK [{finding.get('severity', 'medium')}] {finding.get('title', '')} "
                f"(finding={finding.get('id', '')})"
            )
    for problem in problems:
        print(f"  NO-TRUSTWORTHY-DECISION: {problem}")
    return result["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
