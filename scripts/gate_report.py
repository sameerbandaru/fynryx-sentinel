"""Release gate: fail CI when a Sentinel report contains fully verified defects.

Usage:
    python scripts/gate_report.py report.json
    python scripts/gate_report.py https://sentinel.example/api/runs/<id>/report

Exit code 0 when no finding is release-eligible, 1 when verified defects exist,
2 for invalid input.
"""

import json
import sys
import urllib.request
from pathlib import Path


def load_report(source: str) -> dict:
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=30) as response:
            return json.loads(response.read().decode())
    return json.loads(Path(source).read_text(encoding="utf-8"))


def verified_findings(report: dict) -> list[dict]:
    return [
        finding
        for finding in (report.get("findings") or [])
        if finding.get("release_eligible")
    ]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: gate_report.py <report.json | report-url>", file=sys.stderr)
        return 2
    try:
        report = load_report(args[0])
    except Exception as exc:
        print(f"failed to load report: {exc}", file=sys.stderr)
        return 2
    verified = verified_findings(report)
    findings = report.get("findings") or []
    print(
        f"Sentinel gate: run={report.get('run_id', '')} state={report.get('state', '')} "
        f"findings={len(findings)} verified={len(verified)}"
    )
    for finding in verified:
        print(
            f"  BLOCK [{finding.get('severity', 'medium')}] {finding.get('title', '')} "
            f"(finding={finding.get('id', '')})"
        )
    return 1 if verified else 0


if __name__ == "__main__":
    raise SystemExit(main())
