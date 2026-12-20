"""Read-only local pull-request change intelligence.

Maps changed files from a local diff to reviewed journeys/checks. Explains why
each check was selected or skipped, lists unmapped changed files, and records
elapsed time and cost units (zero model calls). No posting, no merge rights.
"""

import argparse
import fnmatch
import json
import subprocess
import sys
import time
from pathlib import Path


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only PR journey selection")
    parser.add_argument("--registry", required=True, help="JSON list of reviewed journeys")
    parser.add_argument("--changed-files", default=None, help="comma-separated changed files")
    parser.add_argument("--base", default=None)
    parser.add_argument("--head", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    try:
        checks = json.loads(Path(args.registry).read_text(encoding="utf-8"))
        if not isinstance(checks, list):
            raise ValueError("registry must be a JSON list")
    except Exception as exc:
        print(f"failed to load registry: {exc}", file=sys.stderr)
        return 2
    try:
        if args.changed_files:
            changed = [item.strip() for item in args.changed_files.split(",") if item.strip()]
        elif args.base and args.head:
            changed = git_changed_files(args.base, args.head)
        else:
            raise ValueError("provide --changed-files or --base and --head")
    except Exception as exc:
        print(f"failed to read changed files: {exc}", file=sys.stderr)
        return 2
    result = run_intelligence(changed, checks, args.registry)
    text = json.dumps(result, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
