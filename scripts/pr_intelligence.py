"""Pull-request change intelligence with optional GitHub publishing via gh.

Maps changed files from a local diff or a GitHub PR (through the authenticated
``gh`` CLI) to reviewed journeys/checks. Explains why each check was selected
or skipped, lists unmapped changed files, and records elapsed time and cost
units (zero model calls).

Selection is read-only by default. Explicit ``--post-comment`` / ``--status``
flags publish an idempotent PR comment and/or commit status through ``gh``;
Sentinel never merges or pushes code.
"""

import argparse
import fnmatch
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "runtime"))

from sentinel_runtime.integrations.github import (  # noqa: E402
    GhError,
    gh_pr_changed_files,
    gh_pr_info,
    gh_publish_commit_status,
    gh_upsert_pr_comment,
)

COMMENT_MARKER = "<!-- sentinel:pr-intelligence -->"


def select_checks(changed_files: list[str], checks: list[dict]) -> dict:
    selected = []
    skipped = []
    matched_files = set()
    for check in checks:
        patterns = check.get("files") or []
        matched = []
        for changed in changed_files:
            if any(fnmatch.fnmatch(changed, pattern) for pattern in patterns):
                matched.append(changed)
        if matched:
            matched_files.update(matched)
            selected.append(
                {
                    "id": check.get("id"),
                    "name": check.get("name", check.get("id")),
                    "matched_files": sorted(set(matched)),
                    "reason": "changed file matched reviewed journey pattern",
                }
            )
        else:
            skipped.append(
                {
                    "id": check.get("id"),
                    "name": check.get("name", check.get("id")),
                    "reason": "no changed file matched reviewed journey pattern",
                }
            )
    unmapped = sorted(set(changed_files) - matched_files)
    total = len(checks)
    return {
        "changed_files": list(changed_files),
        "selected": selected,
        "skipped": skipped,
        "unmapped_changed_files": unmapped,
        "coverage": {
            "selected": len(selected),
            "total": total,
            "ratio": (len(selected) / total) if total else None,
        },
    }


def git_changed_files(base: str, head: str) -> list[str]:
    proc = subprocess.run(
        ["git", "diff", "--name-only", base, head],
        capture_output=True,
        text=True,
        check=True,
    )
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def run_intelligence(
    changed_files: list[str], checks: list[dict], registry_source: str | None = None
) -> dict:
    started = time.perf_counter()
    result = select_checks(changed_files, checks)
    result.update(
        {
            "registry_source": registry_source,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
            "cost_units": 0,
            "model_calls": 0,
            "read_only": True,
        }
    )
    return result


def _md_cell(value, limit: int = 160) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text.replace("|", "\\|")


def render_pr_comment(result: dict) -> str:
    coverage = result.get("coverage") or {}
    ratio = coverage.get("ratio")
    ratio_text = f"{ratio:.0%}" if isinstance(ratio, (int, float)) else "n/a"
    lines = [
        COMMENT_MARKER,
        "## Sentinel PR journey selection",
        "",
        f"**Coverage:** {coverage.get('selected', 0)}/{coverage.get('total', 0)} "
        f"reviewed journeys selected ({ratio_text})",
        f"**Cost:** {result.get('cost_units', 0)} cost units, "
        f"{result.get('model_calls', 0)} model calls, "
        f"{result.get('elapsed_ms', 0)} ms",
        "",
        "### Selected reviewed journeys",
    ]
    selected = result.get("selected") or []
    if selected:
        lines.extend(
            [
                "| Journey | Matched changed files |",
                "| --- | --- |",
            ]
        )
        for item in selected:
            files = ", ".join(f"`{_md_cell(path)}`" for path in item.get("matched_files") or [])
            lines.append(
                f"| {_md_cell(item.get('name') or item.get('id'))} | {files or '—'} |"
            )
    else:
        lines.append("_No reviewed journey matched the changed files._")
    skipped = result.get("skipped") or []
    if skipped:
        lines.extend(["", "### Skipped reviewed journeys"])
        for item in skipped:
            lines.append(
                f"- {_md_cell(item.get('name') or item.get('id'))} — "
                f"{_md_cell(item.get('reason'))}"
            )
    unmapped = result.get("unmapped_changed_files") or []
    lines.extend(["", "### Unmapped changed files"])
    if unmapped:
        lines.extend(f"- `{_md_cell(path)}`" for path in unmapped[:50])
        if len(unmapped) > 50:
            lines.append(f"- …and {len(unmapped) - 50} more")
    else:
        lines.append("_None_")
    pr = result.get("pr")
    if isinstance(pr, dict):
        lines.extend(
            [
                "",
                f"_PR #{pr.get('number')} @ `{pr.get('headRefOid', '')[:12]}` — "
                "selection is deterministic and uses zero model calls._",
            ]
        )
    lines.append(
        "_Sentinel only selects reviewed journeys; it does not approve or merge this pull request._"
    )
    return "\n".join(lines)


def publish_pr_intelligence(
    result: dict,
    pr: dict,
    *,
    post_comment: bool = False,
    status: str | None = None,
    status_description: str | None = None,
    context: str = "sentinel/pr-intelligence",
) -> list[dict]:
    writes = []
    repo = pr.get("repository")
    if not repo:
        raise GhError("PR repository is missing")
    if post_comment:
        comment = gh_upsert_pr_comment(
            repo,
            pr["number"],
            render_pr_comment(result),
            COMMENT_MARKER,
        )
        writes.append({"kind": "pr_comment", **comment})
    if status:
        coverage = result.get("coverage") or {}
        description = status_description or (
            f"{coverage.get('selected', 0)}/{coverage.get('total', 0)} "
            "reviewed journeys selected"
        )
        published = gh_publish_commit_status(
            repo,
            str(pr.get("headRefOid") or ""),
            state=status,
            context=context,
            description=description,
            target_url=pr.get("url"),
        )
        writes.append({"kind": "commit_status", **published})
    return writes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PR journey selection")
    parser.add_argument("--registry", required=True, help="JSON list of reviewed journeys")
    parser.add_argument("--changed-files", default=None, help="comma-separated changed files")
    parser.add_argument("--base", default=None)
    parser.add_argument("--head", default=None)
    parser.add_argument(
        "--gh-pr",
        default=None,
        help="GitHub PR number, URL, or branch; reads files via authenticated gh",
    )
    parser.add_argument("--repo", default=None, help="GitHub owner/name override")
    parser.add_argument(
        "--post-comment",
        action="store_true",
        help="create/update the idempotent PR comment via gh",
    )
    parser.add_argument(
        "--status",
        choices=["success", "failure", "pending", "error"],
        default=None,
        help="publish a commit status on the PR head via gh",
    )
    parser.add_argument("--status-description", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    try:
        checks = json.loads(Path(args.registry).read_text(encoding="utf-8"))
        if not isinstance(checks, list):
            raise ValueError("registry must be a JSON list")
    except Exception as exc:
        print(f"failed to load registry: {exc}", file=sys.stderr)
        return 2
    if (args.post_comment or args.status) and not args.gh_pr:
        print("--post-comment/--status require --gh-pr", file=sys.stderr)
        return 2
    pr_info = None
    try:
        if args.gh_pr:
            pr_info = gh_pr_info(args.gh_pr, args.repo)
            changed = gh_pr_changed_files(args.gh_pr, pr_info["repository"])
            source = "github-pr"
        elif args.changed_files:
            changed = [item.strip() for item in args.changed_files.split(",") if item.strip()]
            source = "changed-files"
        elif args.base and args.head:
            changed = git_changed_files(args.base, args.head)
            source = "git-diff"
        else:
            raise ValueError("provide --gh-pr, --changed-files, or --base and --head")
    except Exception as exc:
        print(f"failed to read changed files: {exc}", file=sys.stderr)
        return 2
    result = run_intelligence(changed, checks, args.registry)
    result["source"] = source
    if pr_info:
        result["pr"] = pr_info
    try:
        writes = publish_pr_intelligence(
            result,
            pr_info or {},
            post_comment=args.post_comment,
            status=args.status,
            status_description=args.status_description,
        )
    except GhError as exc:
        print(f"GitHub publish failed: {exc}", file=sys.stderr)
        return 2
    if writes:
        result["published"] = writes
        result["read_only"] = False
    text = json.dumps(result, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
