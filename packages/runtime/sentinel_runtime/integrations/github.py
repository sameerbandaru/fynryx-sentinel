"""GitHub integration through the authenticated ``gh`` CLI.

This is intentionally a CLI bridge, not a GitHub App: it works with the
developer's or CI job's existing ``gh`` authentication and can fetch PR files,
upsert an idempotent PR comment, publish a commit status, and create a Check
Run with annotations. The caller chooses when to write; read helpers never
mutate GitHub.
"""

from __future__ import annotations

import json
import re
import subprocess

_PR_URL_RE = re.compile(r"^https?://[^/]+/([^/]+/[^/]+)/pull/(\d+)(?:/.*)?$")
_SAFE_PATH_RE = re.compile(r"^[A-Za-z0-9._/@+-]+$")
CHECK_CONCLUSIONS = {
    "success",
    "failure",
    "neutral",
    "cancelled",
    "skipped",
    "timed_out",
    "action_required",
}
COMMIT_STATUS_STATES = {"error", "failure", "pending", "success"}


class GhError(Exception):
    def __init__(self, message: str):
        super().__init__(message)


def run_gh(args: list[str], *, input_text: str | None = None, timeout: int = 60) -> str:
    try:
        proc = subprocess.run(
            ["gh", *args],
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GhError("gh CLI is not installed or not on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise GhError(f"gh command timed out after {timeout}s") from exc
    if proc.returncode != 0:
        detail = " ".join((proc.stderr or proc.stdout or "").split())[:500]
        raise GhError(f"gh {' '.join(args[:2])} failed: {detail or proc.returncode}")
    return proc.stdout


def _parse_json(text: str, what: str):
    try:
        return json.loads(text or "null")
    except json.JSONDecodeError as exc:
        raise GhError(f"gh returned invalid JSON for {what}") from exc


def repo_from_pr_url(url: str) -> str | None:
    match = _PR_URL_RE.match((url or "").strip())
    if not match:
        return None
    return match.group(1)


def gh_pr_info(pr_ref: str, repo: str | None = None) -> dict:
    args = [
        "pr",
        "view",
        str(pr_ref),
        "--json",
        "number,url,title,headRefOid,baseRefOid,headRefName,baseRefName",
    ]
    if repo:
        args.extend(["--repo", repo])
    data = _parse_json(run_gh(args), "PR metadata")
    if not isinstance(data, dict) or not data.get("number"):
        raise GhError("gh did not return PR metadata")
    url = str(data.get("url") or "")
    derived_repo = repo or repo_from_pr_url(url)
    if not derived_repo:
        raise GhError("could not determine repository for PR; pass --repo owner/name")
    data["repository"] = derived_repo
    return data


def gh_pr_changed_files(pr_ref: str, repo: str | None = None) -> list[str]:
    args = ["pr", "diff", str(pr_ref), "--name-only"]
    if repo:
        args.extend(["--repo", repo])
    output = run_gh(args, timeout=120)
    return sorted({line.strip() for line in output.splitlines() if line.strip()})


def _flatten_pages(data) -> list[dict]:
    if not isinstance(data, list):
        return []
    if data and all(isinstance(page, list) for page in data):
        flat = [item for page in data for item in page]
    else:
        flat = data
    return [item for item in flat if isinstance(item, dict)]


def gh_upsert_pr_comment(repo: str, number: int | str, body: str, marker: str) -> dict:
    if not marker or marker not in body:
        raise GhError("comment body must contain its idempotency marker")
    endpoint = f"repos/{repo}/issues/{number}/comments"
    existing_pages = _parse_json(
        run_gh(["api", "--paginate", "--slurp", endpoint]), "PR comments"
    )
    existing = next(
        (
            comment
            for comment in _flatten_pages(existing_pages)
            if marker in str(comment.get("body") or "")
        ),
        None,
    )
    if existing:
        response = _parse_json(
            run_gh(
                [
                    "api",
                    "-X",
                    "PATCH",
                    f"repos/{repo}/issues/comments/{existing['id']}",
                    "--input",
                    "-",
                ],
                input_text=json.dumps({"body": body}),
            ),
            "updated PR comment",
        )
        return {
            "action": "updated",
            "id": response.get("id", existing.get("id")),
            "url": response.get("html_url", existing.get("html_url")),
        }
    response = _parse_json(
        run_gh(
            ["api", "-X", "POST", endpoint, "--input", "-"],
            input_text=json.dumps({"body": body}),
        ),
        "created PR comment",
    )
    return {
        "action": "created",
        "id": response.get("id"),
        "url": response.get("html_url"),
    }


def gh_publish_commit_status(
    repo: str,
    sha: str,
    *,
    state: str,
    context: str,
    description: str,
    target_url: str | None = None,
) -> dict:
    if state not in COMMIT_STATUS_STATES:
        raise GhError(f"invalid commit status state: {state}")
    payload = {
        "state": state,
        "context": context[:100],
        "description": " ".join(description.split())[:140],
    }
    if target_url:
        payload["target_url"] = target_url
    response = _parse_json(
        run_gh(
            ["api", "-X", "POST", f"repos/{repo}/statuses/{sha}", "--input", "-"],
            input_text=json.dumps(payload),
        ),
        "commit status",
    )
    return {"id": response.get("id"), "url": response.get("url"), "state": state}


def _safe_annotation_path(path: str) -> bool:
    if not path or path.startswith("/") or "://" in path or "\\" in path:
        return False
    if ".." in path.split("/"):
        return False
    return bool(_SAFE_PATH_RE.match(path))


def normalize_annotations(annotations: list[dict] | None) -> list[dict]:
    cleaned = []
    for raw in annotations or []:
        if not isinstance(raw, dict):
            continue
        path = str(raw.get("path") or "").strip()
        if not _safe_annotation_path(path):
            continue
        try:
            start_line = (
                1 if raw.get("start_line") is None else int(raw.get("start_line"))
            )
            end_line = (
                start_line if raw.get("end_line") is None else int(raw.get("end_line"))
            )
        except (TypeError, ValueError):
            continue
        if start_line < 1 or end_line < start_line:
            continue
        level = str(raw.get("annotation_level") or "failure")
        if level not in {"notice", "warning", "failure"}:
            level = "failure"
        message = " ".join(str(raw.get("message") or "").split())
        if not message:
            continue
        cleaned.append(
            {
                "path": path,
                "start_line": start_line,
                "end_line": end_line,
                "annotation_level": level,
                "message": message[:1000],
            }
        )
        if len(cleaned) >= 50:
            break
    return cleaned


def gh_publish_check_run(
    repo: str,
    head_sha: str,
    *,
    name: str,
    conclusion: str,
    title: str,
    summary: str,
    annotations: list[dict] | None = None,
    details_url: str | None = None,
) -> dict:
    if conclusion not in CHECK_CONCLUSIONS:
        raise GhError(f"invalid check-run conclusion: {conclusion}")
    output = {
        "title": " ".join(title.split())[:255],
        "summary": summary[:65000],
    }
    cleaned = normalize_annotations(annotations)
    if cleaned:
        output["annotations"] = cleaned
    payload = {
        "name": name[:100],
        "head_sha": head_sha,
        "status": "completed",
        "conclusion": conclusion,
        "output": output,
    }
    if details_url:
        payload["details_url"] = details_url
    response = _parse_json(
        run_gh(
            ["api", "-X", "POST", f"repos/{repo}/check-runs", "--input", "-"],
            input_text=json.dumps(payload),
        ),
        "check run",
    )
    return {
        "id": response.get("id"),
        "url": response.get("html_url"),
        "conclusion": conclusion,
        "annotations": len(cleaned),
    }
