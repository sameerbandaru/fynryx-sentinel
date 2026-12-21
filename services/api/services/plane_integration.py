"""Project-scoped Plane synchronization with RBAC, link persistence and audit."""

import json
import os
from datetime import UTC, datetime

from auth.governance import record_audit, require_project_role
from sentinel_runtime.integrations.plane import (
    PlaneClient,
    PlaneConfig,
    PlaneError,
    collect_comparison_work_items,
    collect_report_work_items,
    sync_work_items,
)
from sqlalchemy import text


class IntegrationError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _iso(value):
    return value.isoformat() if value is not None else None


def _client(client=None) -> PlaneClient:
    if client is not None:
        return client
    try:
        config = PlaneConfig.from_env()
    except PlaneError as exc:
        raise IntegrationError(str(exc), 503) from exc
    return PlaneClient(config)


def _public_url() -> str | None:
    value = (os.environ.get("SENTINEL_PUBLIC_URL") or "").strip()
    return value.rstrip("/") if value else None


def _upsert_link(
    db,
    *,
    project_id: str,
    internal_type: str,
    internal_id: str,
    work_item_id: str,
    url: str | None,
    metadata: dict,
) -> None:
    db.execute(
        text(
            """insert into integration_links
               (id, project_id, provider, internal_type, internal_id,
                external_type, external_id, url, metadata, updated_at)
               values (gen_random_uuid(), cast(:p as uuid), 'plane',
                       :itype, :iid, 'work_item', :eid, :url,
                       cast(:meta as jsonb), now())
               on conflict (project_id, provider, internal_type, internal_id)
               do update set external_id=excluded.external_id,
                             url=excluded.url,
                             metadata=excluded.metadata,
                             updated_at=now()"""
        ),
        {
            "p": project_id,
            "itype": internal_type,
            "iid": internal_id,
            "eid": work_item_id,
            "url": url,
            "meta": json.dumps(metadata),
        },
    )


def sync_run_to_plane(
    db,
    actor_id: str,
    run_id: str,
    *,
    comparison_id: str | None = None,
    client: PlaneClient | None = None,
) -> dict:
    run = db.execute(
        text(
            """select id, project_id, target_url, objective, state
               from runs where id=cast(:id as uuid)"""
        ),
        {"id": run_id},
    ).first()
    if run is None:
        raise IntegrationError("run not found", 404)
    require_project_role(
        db, actor_id, str(run.project_id), {"author", "approver", "admin"}
    )
    items: list[dict] = []
    link_type = "finding"
    if comparison_id:
        comparison = db.execute(
            text(
                """select id, run_id, decision, payload from comparisons
                   where id=cast(:cid as uuid) and run_id=cast(:rid as uuid)"""
            ),
            {"cid": comparison_id, "rid": run_id},
        ).first()
        if comparison is None:
            raise IntegrationError("comparison not found", 404)
        try:
            items = collect_comparison_work_items(
                comparison.payload or {},
                comparison_id=str(comparison.id),
                run_id=str(run.id),
                public_url=_public_url(),
            )
        except PlaneError as exc:
            raise IntegrationError(str(exc), 422) from exc
        link_type = "comparison_case"
    else:
        findings = db.execute(
            text(
                """select id, category, title, severity, confidence,
                          verification_status, evidence_completeness,
                          release_eligible, expected, actual, routes, elements,
                          failure_signature, assertion, expectation_status,
                          expectation_source, verification_reason
                   from findings where run_id=cast(:id as uuid)
                   order by release_eligible desc, id"""
            ),
            {"id": run_id},
        ).fetchall()
        report = {
            "run_id": str(run.id),
            "target_url": run.target_url,
            "findings": [
                {
                    "id": str(row.id),
                    "category": row.category,
                    "title": row.title,
                    "severity": row.severity,
                    "confidence": row.confidence,
                    "verification_status": row.verification_status,
                    "evidence_completeness": row.evidence_completeness,
                    "release_eligible": row.release_eligible,
                    "expected": row.expected,
                    "actual": row.actual,
                    "routes": row.routes,
                    "elements": row.elements,
                    "failure_signature": row.failure_signature,
                    "assertion": row.assertion,
                    "expectation_status": row.expectation_status,
                    "expectation_source": row.expectation_source,
                    "verification_reason": row.verification_reason,
                }
                for row in findings
            ],
        }
        try:
            items = collect_report_work_items(report, public_url=_public_url())
        except PlaneError as exc:
            raise IntegrationError(str(exc), 422) from exc

    if not items:
        record_audit(
            db,
            actor_id,
            "plane.sync.completed",
            "run",
            run_id,
            project_id=str(run.project_id),
            details={
                "comparison_id": comparison_id,
                "created": 0,
                "updated": 0,
                "note": "no validated blockers to sync",
            },
        )
        return {
            "run_id": run_id,
            "project_id": str(run.project_id),
            "comparison_id": comparison_id,
            "dry_run": False,
            "created": 0,
            "updated": 0,
            "items": [],
        }

    plane = _client(client)
    try:
        result = sync_work_items(plane, items)
    except PlaneError as exc:
        raise IntegrationError(f"Plane sync failed: {exc}", 502) from exc
    by_external_id = {item["external_id"]: item for item in items}
    for entry in result["items"]:
        work_item_id = entry.get("work_item_id")
        if not work_item_id:
            continue
        item = by_external_id.get(entry["external_id"], {})
        metadata = dict(item.get("metadata") or {})
        metadata.update(
            {
                "external_id": entry["external_id"],
                "action": entry["action"],
                "priority": entry.get("priority"),
            }
        )
        internal_id = (
            metadata.get("finding_id")
            if link_type == "finding"
            else entry["external_id"]
        )
        _upsert_link(
            db,
            project_id=str(run.project_id),
            internal_type=link_type,
            internal_id=str(internal_id),
            work_item_id=str(work_item_id),
            url=entry.get("url"),
            metadata=metadata,
        )
    record_audit(
        db,
        actor_id,
        "plane.sync.completed",
        "run",
        run_id,
        project_id=str(run.project_id),
        details={
            "comparison_id": comparison_id,
            "created": result["created"],
            "updated": result["updated"],
            "external_ids": [entry["external_id"] for entry in result["items"]],
        },
    )
    return {
        "run_id": run_id,
        "project_id": str(run.project_id),
        "comparison_id": comparison_id,
        "dry_run": False,
        "created": result["created"],
        "updated": result["updated"],
        "items": result["items"],
    }


def resolve_finding_in_plane(
    db,
    actor_id: str,
    finding_id: str,
    *,
    client: PlaneClient | None = None,
) -> dict:
    row = db.execute(
        text(
            """select f.id, r.project_id from findings f
               join runs r on r.id=f.run_id
               where f.id=cast(:id as uuid)"""
        ),
        {"id": finding_id},
    ).first()
    if row is None:
        raise IntegrationError("finding not found", 404)
    project_id = str(row.project_id)
    require_project_role(db, actor_id, project_id, {"author", "approver", "admin"})
    links = db.execute(
        text(
            """select id, external_id, url, metadata from integration_links
               where project_id=cast(:p as uuid) and provider='plane'
                 and internal_type='finding' and internal_id=:iid"""
        ),
        {"p": project_id, "iid": finding_id},
    ).fetchall()
    if not links:
        return {"finding_id": finding_id, "resolved": 0, "items": []}
    plane = _client(client)
    try:
        states = plane.list_states()
        done_state = plane.done_state_id(states)
        if not done_state:
            raise IntegrationError("Plane project has no completed state", 422)
        results = []
        for link in links:
            try:
                response = plane.update_work_item(
                    str(link.external_id), {"state": done_state}
                )
            except PlaneError as exc:
                if exc.status == 404:
                    continue
                raise
            metadata = dict(link.metadata or {})
            metadata["resolved_at"] = _iso(datetime.now(UTC))
            db.execute(
                text(
                    """update integration_links
                       set metadata=cast(:meta as jsonb), updated_at=now()
                       where id=cast(:id as uuid)"""
                ),
                {"meta": json.dumps(metadata), "id": str(link.id)},
            )
            results.append(
                {
                    "work_item_id": str(response.get("id") or link.external_id),
                    "url": link.url,
                    "state": done_state,
                }
            )
    except PlaneError as exc:
        raise IntegrationError(f"Plane sync failed: {exc}", 502) from exc
    record_audit(
        db,
        actor_id,
        "plane.finding.resolved",
        "finding",
        finding_id,
        project_id=project_id,
        details={"resolved": len(results)},
    )
    return {"finding_id": finding_id, "resolved": len(results), "items": results}


def list_plane_links(db, actor_id: str, project_id: str) -> list[dict]:
    require_project_role(
        db, actor_id, project_id, {"viewer", "author", "approver", "admin"}
    )
    rows = db.execute(
        text(
            """select id, project_id, provider, internal_type, internal_id,
                      external_type, external_id, url, metadata,
                      created_at, updated_at
               from integration_links
               where project_id=cast(:p as uuid) and provider='plane'
               order by updated_at desc, id"""
        ),
        {"p": project_id},
    ).fetchall()
    return [
        {
            "id": str(row.id),
            "project_id": str(row.project_id),
            "provider": row.provider,
            "internal_type": row.internal_type,
            "internal_id": row.internal_id,
            "external_type": row.external_type,
            "external_id": row.external_id,
            "url": row.url,
            "metadata": row.metadata,
            "created_at": _iso(row.created_at),
            "updated_at": _iso(row.updated_at),
        }
        for row in rows
    ]
