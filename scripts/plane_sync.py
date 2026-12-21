"""Sync validated Sentinel blockers to self-hosted Plane work items.

Reads a Sentinel report and/or versioned comparison, extracts only validated
release blockers, and creates/updates Plane work items keyed by a deterministic
``external_id``. Dry-run by default: pass ``--apply`` to write.

Configuration (environment):
  PLANE_BASE_URL, PLANE_WORKSPACE_SLUG, PLANE_API_KEY, PLANE_PROJECT_ID
Optional:
  PLANE_STATE_OPEN_ID, PLANE_STATE_DONE_ID, SENTINEL_PUBLIC_URL
"""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "runtime"))

from sentinel_runtime.integrations.plane import (  # noqa: E402
    PlaneClient,
    PlaneConfig,
    PlaneError,
    collect_comparison_work_items,
    collect_report_work_items,
    sync_work_items,
)


def _load(source: str):
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=30) as response:
            return json.loads(response.read().decode())
    return json.loads(Path(source).read_text(encoding="utf-8-sig"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sync validated Sentinel blockers to self-hosted Plane"
    )
    parser.add_argument("report", nargs="?", help="report JSON file or URL")
    parser.add_argument("--comparison", default=None, help="comparison JSON file")
    parser.add_argument("--comparison-id", default=None, help="comparison record id")
    parser.add_argument(
        "--project-id", default=None, help="Plane project id override"
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write work items (default is dry-run)",
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    if not args.report and not args.comparison:
        print("provide a report path/URL and/or --comparison", file=sys.stderr)
        return 2
    public_url = (os.environ.get("SENTINEL_PUBLIC_URL") or "").strip() or None
    try:
        items: list[dict] = []
        if args.report:
            report = _load(args.report)
            items.extend(collect_report_work_items(report, public_url=public_url))
        if args.comparison:
            payload = _load(args.comparison)
            comparison_id = args.comparison_id or payload.get("comparison_id")
            items.extend(
                collect_comparison_work_items(
                    payload,
                    comparison_id=comparison_id,
                    run_id=(report.get("run_id") if args.report else None),
                    public_url=public_url,
                )
            )
    except (OSError, ValueError, PlaneError) as exc:
        print(f"failed to load Sentinel input: {exc}", file=sys.stderr)
        return 2
    if not items:
        print(
            json.dumps(
                {
                    "dry_run": not args.apply,
                    "created": 0,
                    "updated": 0,
                    "items": [],
                    "note": "no validated blockers to sync",
                },
                indent=2,
            )
        )
        return 0
    try:
        config = PlaneConfig.from_env(project_id=args.project_id)
        client = PlaneClient(config)
        result = sync_work_items(client, items, dry_run=not args.apply)
    except PlaneError as exc:
        print(f"Plane sync failed: {exc}", file=sys.stderr)
        return 2
    result["applied"] = bool(args.apply)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
