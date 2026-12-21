"""Plane (self-hosted) work-item integration.

The client speaks Plane's public REST API v1 and only creates/updates work items
for validated Sentinel blockers. Model-invented or unreviewed findings are never
sent to the tracker. All write payloads carry a deterministic ``external_id`` so
re-syncs are idempotent even if the local link table is lost.
"""

from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from sentinel_runtime.comparisons import validate_comparison

EXTERNAL_SOURCE = "sentinel"
_SLUG_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_ID_RE = re.compile(r"^[A-Za-z0-9-]+$")
_PRIORITY = {
    "critical": "urgent",
    "urgent": "urgent",
    "high": "high",
    "medium": "medium",
    "low": "low",
}


class PlaneError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _clean(value) -> str:
    return str(value or "").strip()


def _short(value, limit: int = 240) -> str:
    text = " ".join(_clean(value).split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _plain(value) -> str:
    """Strip angle brackets from plain-text titles as defense in depth."""
    return _clean(value).replace("<", "").replace(">", "")


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _json_block(value) -> str:
    return _esc(json.dumps(value, indent=2, sort_keys=True, default=str))


def _p(value) -> str:
    return f"<p>{_esc(value)}</p>"


class PlaneConfig:
    def __init__(
        self,
        *,
        base_url: str,
        workspace_slug: str,
        api_key: str,
        project_id: str,
        open_state_id: str | None = None,
        done_state_id: str | None = None,
        timeout: float = 15.0,
    ):
        base = _clean(base_url).rstrip("/")
        workspace = _clean(workspace_slug)
        project = _clean(project_id)
        key = _clean(api_key)
        missing = [
            name
            for name, value in (
                ("PLANE_BASE_URL", base),
                ("PLANE_WORKSPACE_SLUG", workspace),
                ("PLANE_API_KEY", key),
                ("PLANE_PROJECT_ID", project),
            )
            if not value
        ]
        if missing:
            raise PlaneError(
                "Plane integration is not configured; missing " + ", ".join(missing)
            )
        if not base.startswith(("http://", "https://")):
            raise PlaneError("PLANE_BASE_URL must start with http:// or https://")
        if not _SLUG_RE.match(workspace):
            raise PlaneError("PLANE_WORKSPACE_SLUG contains invalid characters")
        if not _ID_RE.match(project):
            raise PlaneError("PLANE_PROJECT_ID contains invalid characters")
        self.base_url = base
        self.workspace_slug = workspace
        self.api_key = key
        self.project_id = project
        self.open_state_id = _clean(open_state_id) or None
        self.done_state_id = _clean(done_state_id) or None
        self.timeout = timeout

    @classmethod
    def from_env(cls, project_id: str | None = None, environ=None) -> PlaneConfig:
        env = os.environ if environ is None else environ
        return cls(
            base_url=env.get("PLANE_BASE_URL", ""),
            workspace_slug=env.get("PLANE_WORKSPACE_SLUG", ""),
            api_key=env.get("PLANE_API_KEY", ""),
            project_id=project_id or env.get("PLANE_PROJECT_ID", ""),
            open_state_id=env.get("PLANE_STATE_OPEN_ID"),
            done_state_id=env.get("PLANE_STATE_DONE_ID"),
            timeout=float(env.get("PLANE_TIMEOUT_SECONDS", "15")),
        )

    def public_dict(self) -> dict:
        return {
            "configured": True,
            "base_url": self.base_url,
            "workspace_slug": self.workspace_slug,
            "project_id": self.project_id,
            "api_key_configured": True,
        }


def plane_config_status(environ=None) -> dict:
    env = os.environ if environ is None else environ
    base_url = _clean(env.get("PLANE_BASE_URL")).rstrip("/")
    workspace = _clean(env.get("PLANE_WORKSPACE_SLUG"))
    project = _clean(env.get("PLANE_PROJECT_ID"))
    key_configured = bool(_clean(env.get("PLANE_API_KEY")))
    return {
        "configured": bool(base_url and workspace and project and key_configured),
        "base_url": base_url,
        "workspace_slug": workspace,
        "project_id": project,
        "api_key_configured": key_configured,
    }


class PlaneClient:
    def __init__(self, config: PlaneConfig):
        self.config = config

    def _url(self, path: str) -> str:
        path = path.lstrip("/")
        return (
            f"{self.config.base_url}/api/v1/workspaces/"
            f"{urllib.parse.quote(self.config.workspace_slug, safe='')}/projects/"
            f"{urllib.parse.quote(self.config.project_id, safe='')}/{path}"
        )

    def request(self, method: str, path: str, payload: dict | None = None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            self._url(path),
            data=data,
            method=method,
            headers={
                "X-API-Key": self.config.api_key,
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                raw = response.read()
                if not raw:
                    return None
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            raise PlaneError(
                f"Plane API request failed ({exc.code}){': ' + detail if detail else ''}",
                status=exc.code,
            ) from exc
        except urllib.error.URLError as exc:
            raise PlaneError(f"Plane API request failed: {exc.reason}") from exc
        except TimeoutError as exc:
            raise PlaneError("Plane API request timed out") from exc

    def list_states(self) -> list[dict]:
        data = self.request("GET", "states/")
        if isinstance(data, dict):
            results = data.get("results") or []
        elif isinstance(data, list):
            results = data
        else:
            results = []
        return [item for item in results if isinstance(item, dict)]

    def list_work_items(self, page_size: int = 100) -> list[dict]:
        items: list[dict] = []
        cursor: str | None = None
        for _ in range(100):
            query = f"?per_page={max(1, min(page_size, 100))}"
            if cursor:
                query += f"&cursor={urllib.parse.quote(cursor, safe='')}"
            data = self.request("GET", "work-items/" + query)
            if isinstance(data, dict):
                results = data.get("results") or []
                items.extend(item for item in results if isinstance(item, dict))
                if not data.get("next_page_results"):
                    break
                next_cursor = data.get("next_cursor")
                if not next_cursor or next_cursor == cursor:
                    break
                cursor = str(next_cursor)
            elif isinstance(data, list):
                items.extend(item for item in data if isinstance(item, dict))
                break
            else:
                break
        return items

    def create_work_item(self, payload: dict) -> dict:
        data = self.request("POST", "work-items/", payload)
        if not isinstance(data, dict) or not data.get("id"):
            raise PlaneError("Plane API returned an invalid work item response")
        return data

    def update_work_item(self, work_item_id: str, payload: dict) -> dict:
        if not _ID_RE.match(_clean(work_item_id)):
            raise PlaneError("invalid Plane work item id")
        data = self.request("PATCH", f"work-items/{work_item_id}/", payload)
        if not isinstance(data, dict) or not data.get("id"):
            raise PlaneError("Plane API returned an invalid work item response")
        return data

    def get_work_item(self, work_item_id: str) -> dict | None:
        if not _ID_RE.match(_clean(work_item_id)):
            raise PlaneError("invalid Plane work item id")
        try:
            data = self.request("GET", f"work-items/{work_item_id}/")
        except PlaneError as exc:
            if exc.status == 404:
                return None
            raise
        return data if isinstance(data, dict) else None

    def work_item_url(self, work_item_id: str) -> str:
        return (
            f"{self.config.base_url}/{self.config.workspace_slug}/projects/"
            f"{self.config.project_id}/issues/{work_item_id}"
        )

    def open_state_id(self, states: list[dict]) -> str | None:
        if self.config.open_state_id:
            return self.config.open_state_id
        for group in ("unstarted", "backlog", "started"):
            for state in states:
                if state.get("group") == group and state.get("id"):
                    return str(state["id"])
        return None

    def done_state_id(self, states: list[dict]) -> str | None:
        if self.config.done_state_id:
            return self.config.done_state_id
        for state in states:
            if state.get("group") == "completed" and state.get("id"):
                return str(state["id"])
        return None


def is_validated_blocker(finding: dict) -> bool:
    """Mirror the release-gate blocker contract; never ticket model guesses."""
    if not isinstance(finding, dict):
        return False
    return (
        finding.get("release_eligible") is True
        and finding.get("verification_status") == "CONFIRMED"
        and finding.get("evidence_completeness") == "COMPLETE"
        and finding.get("expectation_status") == "VALIDATED"
    )


def _priority(severity) -> str:
    return _PRIORITY.get(_clean(severity).lower(), "medium")


def _work_item(
    *,
    external_id: str,
    name: str,
    description_html: str,
    priority: str,
    metadata: dict | None = None,
) -> dict:
    return {
        "external_id": external_id,
        "name": _short(name, 250),
        "description_html": description_html,
        "priority": priority,
        "external_source": EXTERNAL_SOURCE,
        "metadata": metadata or {},
    }


def build_finding_work_item(
    finding: dict,
    *,
    run: dict | None = None,
    public_url: str | None = None,
) -> dict | None:
    if not is_validated_blocker(finding):
        return None
    finding_id = _clean(finding.get("id"))
    if not finding_id:
        return None
    title = _short(_plain(finding.get("title") or "Validated defect"), 200)
    parts = [
        "<h2>Validated Sentinel defect</h2>",
        _p(
            "This work item was created from a deterministic, two-attempt "
            "verification with a reviewed expectation. Unreviewed or "
            "model-invented findings are never synced."
        ),
        f"<p><strong>Finding:</strong> {_esc(finding_id)}</p>",
        f"<p><strong>Severity:</strong> {_esc(finding.get('severity', 'unknown'))}</p>",
        f"<p><strong>Verification:</strong> {_esc(finding.get('verification_status'))} "
        f"/ {_esc(finding.get('evidence_completeness'))} "
        f"/ expectation {_esc(finding.get('expectation_status'))}</p>",
        f"<p><strong>Expected:</strong> {_esc(finding.get('expected'))}</p>",
        f"<p><strong>Actual:</strong> {_esc(finding.get('actual'))}</p>",
    ]
    if run:
        parts.extend(
            [
                f"<p><strong>Run:</strong> {_esc(run.get('id'))}</p>",
                f"<p><strong>Target:</strong> {_esc(run.get('target_url'))}</p>",
                f"<p><strong>Build:</strong> {_esc(run.get('build') or run.get('build_id') or '')}</p>",
            ]
        )
    if finding.get("routes") or finding.get("elements"):
        parts.append("<p><strong>Routes / elements:</strong></p>")
        parts.append(f"<pre>{_json_block({'routes': finding.get('routes'), 'elements': finding.get('elements')})}</pre>")
    if finding.get("assertion") or finding.get("expectation_source"):
        parts.append("<p><strong>Reviewed assertion / provenance:</strong></p>")
        parts.append(
            f"<pre>{_json_block({'assertion': finding.get('assertion'), 'expectation_source': finding.get('expectation_source')})}</pre>"
        )
    if public_url:
        parts.append(
            f"<p><a href=\"{_esc(public_url.rstrip('/'))}/runs/{_esc(run.get('id') if run else '')}\">"
            "Open in Sentinel</a></p>"
        )
    parts.append(
        "<hr><p><em>Sentinel sync marker: finding — this description is refreshed on re-sync.</em></p>"
    )
    return _work_item(
        external_id=f"finding:{finding_id}",
        name=f"[Sentinel] {finding.get('severity', 'medium')}: {title}",
        description_html="".join(parts),
        priority=_priority(finding.get("severity")),
        metadata={
            "finding_id": finding_id,
            "run_id": _clean(run.get("id")) if run else None,
        },
    )


def collect_report_work_items(
    report: dict, *, public_url: str | None = None
) -> list[dict]:
    if not isinstance(report, dict):
        raise PlaneError("report must be a JSON object")
    findings = report.get("findings")
    if not isinstance(findings, list):
        raise PlaneError("report findings must be a list")
    run = {
        "id": report.get("run_id"),
        "target_url": report.get("target_url"),
        "build": report.get("build") or report.get("build_id"),
    }
    items = []
    for finding in findings:
        item = build_finding_work_item(finding, run=run, public_url=public_url)
        if item is not None:
            items.append(item)
    return items


def build_comparison_case_work_item(
    blocker: dict,
    payload: dict,
    *,
    comparison_id: str | None = None,
    run_id: str | None = None,
    public_url: str | None = None,
) -> dict:
    case_id = _clean(blocker.get("case_id"))
    rule = payload.get("rule") if isinstance(payload.get("rule"), dict) else {}
    rule_id = _clean(rule.get("id")) or "rule"
    candidate = payload.get("candidate_build") if isinstance(payload.get("candidate_build"), dict) else {}
    reference = payload.get("reference_build") if isinstance(payload.get("reference_build"), dict) else {}
    candidate_id = _clean(candidate.get("id")) or "candidate"
    comparison_key = _clean(comparison_id) or _clean(payload.get("comparison_id")) or (
        f"{rule_id}:{candidate_id}"
    )
    case = next(
        (
            item
            for item in (payload.get("cases") or [])
            if isinstance(item, dict) and item.get("case_id") == case_id
        ),
        {},
    )
    parts = [
        "<h2>Validated Sentinel comparison blocker</h2>",
        _p(
            "A reviewed rule case failed twice on the candidate build and "
            "passed twice on the reference build. The same unchanged test "
            "digest was used for both builds."
        ),
        f"<p><strong>Comparison:</strong> {_esc(comparison_id or comparison_key)}</p>",
        f"<p><strong>Rule:</strong> {_esc(rule_id)}</p>",
        f"<p><strong>Case:</strong> {_esc(case_id)}</p>",
        f"<p><strong>Expected:</strong> {_esc(blocker.get('expected', case.get('expected')))}</p>",
        f"<p><strong>Candidate actuals (two attempts):</strong> {_esc(json.dumps(blocker.get('candidate_actuals', [])))}</p>",
        f"<p><strong>Candidate build:</strong> {_esc(candidate_id)} — {_esc(candidate.get('target_url'))}</p>",
        f"<p><strong>Reference build:</strong> {_esc(reference.get('id'))} — {_esc(reference.get('target_url'))}</p>",
        f"<p><strong>Test SHA-256:</strong> {_esc(case.get('test_sha256', ''))}</p>",
        f"<p><strong>Evidence IDs:</strong> {_esc(', '.join(case.get('evidence_ids') or []))}</p>",
    ]
    if public_url and run_id:
        parts.append(
            f"<p><a href=\"{_esc(public_url.rstrip('/'))}/runs/{_esc(run_id)}\">"
            "Open in Sentinel</a></p>"
        )
    parts.append(
        "<hr><p><em>Sentinel sync marker: comparison case — refreshed on re-sync.</em></p>"
    )
    return _work_item(
        external_id=f"comparison:{comparison_key}:{case_id}",
        name=_short(
            _plain(f"[Sentinel] {rule_id}: case {case_id} failed on {candidate_id}"),
            250,
        ),
        description_html="".join(parts),
        priority="high",
        metadata={
            "comparison_id": _clean(comparison_id) or None,
            "rule_id": rule_id,
            "case_id": case_id,
            "candidate_build_id": candidate_id,
        },
    )


def collect_comparison_work_items(
    payload: dict,
    *,
    comparison_id: str | None = None,
    run_id: str | None = None,
    public_url: str | None = None,
) -> list[dict]:
    validation = validate_comparison(payload)
    if validation["problems"]:
        raise PlaneError(
            "refusing to sync an untrustworthy comparison: "
            + "; ".join(validation["problems"])
        )
    if validation["decision"] != "BLOCK":
        return []
    return [
        build_comparison_case_work_item(
            blocker,
            payload,
            comparison_id=comparison_id,
            run_id=run_id,
            public_url=public_url,
        )
        for blocker in validation["blockers"]
    ]


def sync_work_items(
    client: PlaneClient,
    items: list[dict],
    *,
    dry_run: bool = False,
    reopen: bool = False,
) -> dict:
    """Create missing work items and refresh existing ones by external_id.

    Existing items keep their human workflow state unless ``reopen`` is true.
    No work item is created for an empty item list, so a clean report is a no-op.
    """
    if not items:
        return {"dry_run": dry_run, "created": 0, "updated": 0, "items": []}
    existing = {
        _clean(item.get("external_id")): item
        for item in client.list_work_items()
        if item.get("external_source") == EXTERNAL_SOURCE and _clean(item.get("external_id"))
    }
    states = client.list_states()
    open_state = client.open_state_id(states)
    results = []
    created = 0
    updated = 0
    for item in items:
        external_id = _clean(item.get("external_id"))
        current = existing.get(external_id)
        payload = {
            "name": item["name"],
            "description_html": item["description_html"],
            "priority": item.get("priority", "medium"),
            "external_source": EXTERNAL_SOURCE,
            "external_id": external_id,
        }
        if open_state and (reopen or current is None):
            payload["state"] = open_state
        if current is not None:
            work_item_id = _clean(current.get("id"))
            if not dry_run:
                response = client.update_work_item(work_item_id, payload)
                work_item_id = _clean(response.get("id")) or work_item_id
            updated += 1
            action = "update"
        else:
            work_item_id = None
            if not dry_run:
                response = client.create_work_item(payload)
                work_item_id = _clean(response.get("id"))
            created += 1
            action = "create"
        results.append(
            {
                "action": action,
                "external_id": external_id,
                "work_item_id": work_item_id,
                "url": client.work_item_url(work_item_id) if work_item_id else None,
                "name": item["name"],
                "priority": payload["priority"],
            }
        )
    return {
        "dry_run": dry_run,
        "created": created,
        "updated": updated,
        "items": results,
    }
