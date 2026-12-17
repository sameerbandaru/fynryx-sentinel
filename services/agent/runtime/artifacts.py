"""Persist candidate evidence: upload bytes to object storage and link artifacts.

Evidence completeness requires screenshot, trace, and action_log artifacts linked
to the finding; verification_attempts are added by the verifier.
"""

import hashlib
import json
import uuid

from sqlalchemy import text


def _step_dicts(steps):
    return [step.model_dump(mode="json") if hasattr(step, "model_dump") else step for step in steps]


def upload_artifact(
    db,
    store,
    run_id,
    kind,
    content_type,
    data: bytes,
    policy_version: str = "v1",
    redaction_status: str = "CLEAN",
) -> str:
    """Upload content and record artifact metadata. Returns the artifact id."""
    artifact_id = str(uuid.uuid4())
    key = f"runs/{run_id}/{kind}/{artifact_id}"
    store.put(key, data, content_type)
    db.execute(
        text(
            """insert into artifacts
               (id, run_id, kind, content_type, storage_key, sha256, size,
                redaction_status, policy_version)
               values (cast(:id as uuid), cast(:run as uuid), :kind, :ct, :key,
                       :sha, :size, :red, :pv)"""
        ),
        {
            "id": artifact_id,
            "run": run_id,
            "kind": kind,
            "ct": content_type,
            "key": key,
            "sha": hashlib.sha256(data).hexdigest(),
            "size": len(data),
            "red": redaction_status,
            "pv": policy_version,
        },
    )
    return artifact_id


def link_evidence(db, finding_id, artifact_id, role: str) -> None:
    db.execute(
        text(
            """insert into finding_evidence (finding_id, artifact_id, role)
               values (cast(:f as uuid), cast(:a as uuid), :role)
               on conflict do nothing"""
        ),
        {"f": finding_id, "a": artifact_id, "role": role},
    )


def persist_candidate_evidence(
    db,
    lease,
    finding_id,
    candidate,
    browser_ctx,
    store,
    policy_version: str = "v1",
) -> None:
    """Store trace, action log, and masked screenshot for a newly emitted finding.

    Idempotent across crash recovery: roles already linked to the finding are
    left untouched so retries never duplicate evidence.
    """
    existing = {
        row.role
        for row in db.execute(
            text("select role from finding_evidence where finding_id=cast(:f as uuid)"),
            {"f": finding_id},
        ).fetchall()
    }
    steps = _step_dicts(candidate.trace)
    trace_bytes = json.dumps(steps).encode()
    action_log_bytes = json.dumps(
        {"steps": steps, "routes": list(candidate.routes or [])}
    ).encode()

    artifacts = [
        ("trace", "application/json", trace_bytes),
        ("action_log", "application/json", action_log_bytes),
    ]
    screenshot = getattr(browser_ctx, "screenshot", None)
    if callable(screenshot):
        png = screenshot()
        if png:
            artifacts.append(("screenshot", "image/png", png))

    for kind, content_type, data in artifacts:
        if kind in existing:
            continue
        artifact_id = upload_artifact(
            db,
            store,
            lease.run_id,
            kind,
            content_type,
            data,
            policy_version=policy_version,
        )
        link_evidence(db, finding_id, artifact_id, kind)
