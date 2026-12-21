"""Publish Sentinel release-gate results to a GitHub PR using ``gh``.

Reads a Sentinel report and optional versioned comparison, evaluates the same
deterministic gate as ``scripts/gate_report.py`` (exit 0/1/2), then optionally:

  --comment        create/update one idempotent PR comment
  --check-run      create a Check Run with annotations for source-located blockers
  --commit-status  publish a commit status on the PR head

Requires the authenticated ``gh`` CLI and a PR reference. No GitHub App or
long-lived webhook service is needed for on-demand or CI use.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "runtime"))

from gate_report import evaluate_gate, load_report  # noqa: E402
from sentinel_runtime.integrations.github import (  # noqa: E402
    GhError,
    gh_pr_info,
    gh_publish_check_run,
    gh_publish_commit_status,
    gh_upsert_pr_comment,
    normalize_annotations,
)

COMMENT_MARKER = "<!-- sentinel:gate -->"
CHECK_NAME = "Sentinel Release Gate"
STATUS_CONTEXT = "sentinel/release-gate"


def _decision_label(exit_code: int) -> str:
    if exit_code == 0:
        return "PASS"
    if exit_code == 1:
        return "BLOCK"
    return "NO_TRUSTWORTHY_DECISION"


def _md_cell(value, limit: int = 180) -> str:
    text = " ".join(str(value if value is not None else "").split())
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text.replace("|", "\\|")


def _finding_annotation(blocker: dict) -> dict | None:
    path = blocker.get("file") or blocker.get("path")
    if not isinstance(path, str) or not path.strip():
        return None
    try:
        start_line = int(blocker.get("line") or blocker.get("start_line") or 1)
    except (TypeError, ValueError):
        start_line = 1
    message = (
        f"{blocker.get('title') or 'Validated blocker'}: "
        f"expected {blocker.get('expected', '')}; "
        f"actual {blocker.get('actual', '')}"
    )
    return {
        "path": path.strip(),
        "start_line": start_line,
        "end_line": start_line,
        "annotation_level": "failure",
        "message": message,
    }


def build_gate_publication(result: dict, report: dict) -> dict:
    exit_code = int(result.get("exit_code", 2))
    label = _decision_label(exit_code)
    blockers = result.get("blockers") or []
    problems = result.get("problems") or []
    comparison_result = result.get("comparison_result")
    findings = report.get("findings") if isinstance(report.get("findings"), list) else []
    verified = len(blockers)
    lines = [
        f"## Sentinel release gate: {label}",
        "",
        f"- **Run:** `{_md_cell(report.get('run_id', ''))}` ({_md_cell(report.get('state', ''))})",
        f"- **Target:** `{_md_cell(report.get('target_url', ''))}`",
        f"- **Build:** `{_md_cell(report.get('build') or report.get('build_id') or 'n/a')}`",
        f"- **Findings:** {len(findings)} total, {verified} validated blocker(s)",
        f"- **Gate exit code:** `{exit_code}`",
    ]
    if isinstance(comparison_result, dict):
        lines.append(
            f"- **Comparison decision:** `{comparison_result.get('decision', '')}`"
        )
    if blockers:
        lines.extend(["", "### Blockers"])
        for blocker in blockers:
            if "case_id" in blocker:
                actuals = ", ".join(
                    str(item) for item in blocker.get("candidate_actuals") or []
                )
                lines.append(
                    f"- **Case `{_md_cell(blocker.get('case_id'))}`** — "
                    f"expected `{_md_cell(blocker.get('expected'))}`, "
                    f"candidate actuals `{_md_cell(actuals)}`"
                )
            else:
                lines.append(
                    f"- **[{_md_cell(blocker.get('severity', 'medium'))}] "
                    f"{_md_cell(blocker.get('title'))}** — "
                    f"expected `{_md_cell(blocker.get('expected'))}`, "
                    f"actual `{_md_cell(blocker.get('actual'))}`"
                )
    if problems:
        lines.extend(["", "### No-trustworthy-decision problems"])
        lines.extend(f"- {_md_cell(problem, 400)}" for problem in problems)
    if isinstance(comparison_result, dict) and comparison_result.get("cases"):
        lines.extend(["", "### Comparison cases", "| Case | Result |", "| --- | --- |"])
        for case_id, outcome in sorted(comparison_result["cases"].items()):
            lines.append(f"| `{_md_cell(case_id)}` | {_md_cell(outcome)} |")
    lines.extend(
        [
            "",
            "_Deterministic release gate: only reviewed expectations and "
            "two-attempt evidence can block a release. No model judgment is used here._",
        ]
    )
    summary = "\n".join(lines)
    comment_body = f"{COMMENT_MARKER}\n{summary}"
    annotations = normalize_annotations(
        [
            annotation
            for blocker in blockers
            if isinstance(blocker, dict)
            for annotation in [_finding_annotation(blocker)]
            if annotation
        ]
    )
    if exit_code == 0:
        conclusion = "success"
        status_state = "success"
        title = "Sentinel gate passed"
        description = f"{len(findings)} findings, 0 validated blockers"
    elif exit_code == 1:
        conclusion = "failure"
        status_state = "failure"
        title = f"Sentinel gate blocked: {verified} validated blocker(s)"
        description = f"Blocked by {verified} validated blocker(s)"
    else:
        conclusion = "failure"
        status_state = "failure"
        title = "Sentinel gate: no trustworthy decision"
        description = f"No trustworthy decision ({len(problems)} problem(s))"
    return {
        "decision": label,
        "exit_code": exit_code,
        "title": title,
        "summary": summary,
        "comment_body": comment_body,
        "conclusion": conclusion,
        "status_state": status_state,
        "status_description": description,
        "annotations": annotations,
    }


def publish_gate(
    result: dict,
    report: dict,
    pr: dict,
    *,
    comment: bool = False,
    check_run: bool = False,
    commit_status: bool = False,
) -> list[dict]:
    publication = build_gate_publication(result, report)
    repo = pr.get("repository")
    if not repo:
        raise GhError("PR repository is missing")
    writes = []
    if comment:
        writes.append(
            {
                "kind": "pr_comment",
                **gh_upsert_pr_comment(
                    repo,
                    pr["number"],
                    publication["comment_body"],
                    COMMENT_MARKER,
                ),
            }
        )
    if check_run:
        writes.append(
            {
                "kind": "check_run",
                **gh_publish_check_run(
                    repo,
                    str(pr.get("headRefOid") or ""),
                    name=CHECK_NAME,
                    conclusion=publication["conclusion"],
                    title=publication["title"],
                    summary=publication["summary"],
                    annotations=publication["annotations"],
                    details_url=pr.get("url"),
                ),
            }
        )
    if commit_status:
        writes.append(
            {
                "kind": "commit_status",
                **gh_publish_commit_status(
                    repo,
                    str(pr.get("headRefOid") or ""),
                    state=publication["status_state"],
                    context=STATUS_CONTEXT,
                    description=publication["status_description"],
                    target_url=pr.get("url"),
                ),
            }
        )
    return writes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish Sentinel gate to a PR via gh")
    parser.add_argument("report", help="report JSON file or URL")
    parser.add_argument("--comparison", default=None, help="comparison JSON file")
    parser.add_argument("--expect-target", default=None)
    parser.add_argument("--expect-build", default=None)
    parser.add_argument("--require-comparison", action="store_true")
    parser.add_argument("--pr", required=True, help="GitHub PR number, URL, or branch")
    parser.add_argument("--repo", default=None, help="GitHub owner/name override")
    parser.add_argument("--comment", action="store_true")
    parser.add_argument("--check-run", action="store_true")
    parser.add_argument("--commit-status", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="render without publishing")
    parser.add_argument("--out", default=None, help="write decision/publication JSON")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    if not (args.comment or args.check_run or args.commit_status):
        print(
            "select at least one of --comment, --check-run, --commit-status",
            file=sys.stderr,
        )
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
    publication = build_gate_publication(result, report)
    try:
        pr = gh_pr_info(args.pr, args.repo)
    except GhError as exc:
        print(f"GitHub publish failed: {exc}", file=sys.stderr)
        return 2
    payload = {
        "exit_code": result["exit_code"],
        "decision": publication["decision"],
        "pr": pr,
        "check_run": {
            "name": CHECK_NAME,
            "conclusion": publication["conclusion"],
            "title": publication["title"],
            "summary": publication["summary"],
            "annotations": publication["annotations"],
        },
        "comment_body": publication["comment_body"],
    }
    if not args.dry_run:
        try:
            payload["published"] = publish_gate(
                result,
                report,
                pr,
                comment=args.comment,
                check_run=args.check_run,
                commit_status=args.commit_status,
            )
        except GhError as exc:
            print(f"GitHub publish failed: {exc}", file=sys.stderr)
            return 2
    text = json.dumps(payload, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text)
    # Publishing succeeded; the gate decision is in ``exit_code`` and in the
    # posted comment/check. Use scripts/gate_report.py as the merge gate.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
