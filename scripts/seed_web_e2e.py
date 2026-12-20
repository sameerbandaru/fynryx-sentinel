"""Seed deterministic data for the live web e2e suite.

Resets the test database, seeds a signed-in user, authorized target, runs,
findings, evidence artifacts (including a real MinIO object), verification
attempts, and writes a Playwright storageState file with a valid session.
"""

import base64
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))
sys.path.insert(0, str(ROOT / "packages" / "runtime"))

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:55432/sentinel_test",
)
os.environ.setdefault("MINIO_ENDPOINT", "localhost:9000")
os.environ.setdefault("MINIO_ACCESS_KEY", "minio")
os.environ.setdefault("MINIO_SECRET_KEY", "minio123")

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

COMPLETED_RUN = "11111111-1111-4111-8111-111111111111"
CANCELLED_RUN = "22222222-2222-4222-8222-222222222222"
FINDING_CONFIRMED = "33333333-3333-4333-8333-333333333333"
FINDING_UNVERIFIED = "44444444-4444-4444-8444-444444444444"
FINDING_WITHHELD = "55555555-5555-4555-8555-555555555555"
FINDING_EXPIRED = "66666666-6666-4666-8666-666666666666"
FINDING_LOADFAIL = "77777777-7777-4777-8777-777777777777"
FINDING_REJECTED = "88888888-8888-4888-8888-888888888888"

CSRF_TOKEN = "web-e2e-csrf-token"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _finding(
    db,
    finding_id,
    run_id,
    title,
    status,
    completeness,
    eligible,
    signature,
    *,
    expectation_status=None,
    expectation_source=None,
    assertion=None,
    verification_reason=None,
):
    expectation_status = expectation_status or ("VALIDATED" if eligible else "UNREVIEWED")
    expectation_source = expectation_source or {
        "id": "checkout-total-3-seats",
        "kind": "TEXT_CONTAINS",
        "target": "#total",
        "expected": "360.00",
        "source": "docs/rules/checkout-pricing.md",
        "version": "1",
    }
    assertion = assertion or {
        "kind": "TEXT_CONTAINS",
        "target": "#total",
        "expected": "360.00",
    }
    db.execute(
        text(
            """insert into findings
               (id, run_id, fingerprint, category, title, severity, confidence,
                verification_status, evidence_completeness, release_eligible,
                expected, actual, routes, elements, failure_signature, assertion,
                expectation_status, expectation_source, verification_reason)
               values (cast(:id as uuid), cast(:run as uuid), :fp, 'FUNCTIONAL',
                       :title, 'medium', 0.5, :vs, :ec, :re, :exp, :act,
                       '["/checkout"]'::jsonb, '["#total"]'::jsonb, :sig,
                       cast(:assertion as jsonb), :xs, cast(:xsrc as jsonb), :vr)"""
        ),
        {
            "id": finding_id,
            "run": run_id,
            "fp": f"web-e2e-{signature}",
            "title": title,
            "vs": status,
            "ec": completeness,
            "re": eligible,
            "exp": "total equals fare times seats",
            "act": "total stayed at 120.00 after selecting 3 seats",
            "sig": signature,
            "assertion": json.dumps(assertion),
            "xs": expectation_status,
            "xsrc": json.dumps(expectation_source),
            "vr": verification_reason,
        },
    )


def _artifact(
    db,
    store,
    run_id,
    *,
    kind="screenshot",
    content_type="image/png",
    key=None,
    data=None,
    redaction="CLEAN",
    expires_sql="null",
):
    artifact_id = str(uuid.uuid4())
    if key is None:
        key = f"runs/web-e2e/{artifact_id}"
    if data is not None:
        store.put(key, data, content_type)
    db.execute(
        text(
            f"""insert into artifacts
                (id, run_id, kind, content_type, storage_key, sha256, size,
                 redaction_status, policy_version, expires_at)
                values (cast(:id as uuid), cast(:run as uuid), :kind, :ct, :key,
                        :sha, :size, :red, 'v1', {expires_sql})"""
        ),
        {
            "id": artifact_id,
            "run": run_id,
            "kind": kind,
            "ct": content_type,
            "key": key,
            "sha": hashlib.sha256(data or b"").hexdigest(),
            "size": len(data or b""),
            "red": redaction,
        },
    )
    return artifact_id


def _link(db, finding_id, artifact_id, role):
    db.execute(
        text(
            """insert into finding_evidence (finding_id, artifact_id, role)
               values (cast(:f as uuid), cast(:a as uuid), :role)"""
        ),
        {"f": finding_id, "a": artifact_id, "role": role},
    )


def seed(db, store):
    from auth.passwords import hash_password
    from auth.sessions import create_session

    db.execute(
        text(
            """insert into users (id, email, password_hash, role)
               values (gen_random_uuid(), 'a@fynryx.dev', :h, 'member')"""
        ),
        {"h": hash_password("secret")},
    )
    user_id = db.scalar(text("select id from users where email='a@fynryx.dev'"))
    project_id = db.scalar(
        text("insert into projects (id, name) values (gen_random_uuid(), 'default') returning id")
    )
    db.execute(
        text(
            """insert into authorized_targets
               (id, project_id, url_pattern, mode, active, approved_by, approved_at,
                expires_at)
               values (gen_random_uuid(), :p, 'http://demo-booking%', 'SAFE_TEST',
                       true, 'seed', now(), null),
                      (gen_random_uuid(), :p, 'http://localhost:3011', 'SAFE_TEST',
                       true, 'seed', now(), null),
                      (gen_random_uuid(), :p, 'http://localhost:3012', 'SAFE_TEST',
                       true, 'seed', now(), null),
                      (gen_random_uuid(), :p, 'http://expired.example', 'SAFE_TEST',
                       true, 'seed', now(), now() - interval '1 day')"""
        ),
        {"p": project_id},
    )
    rule = {
        "id": "checkout-fare",
        "kind": "QUANTITY_UNIT_FARE",
        "target_url": "http://localhost:3011/checkout",
        "route": "/checkout",
        "quantity_control": "Seats",
        "result_target": "#total",
        "unit_fare": "120.00",
        "precision": 2,
        "promotion_condition": "none",
        "options": ["1", "2", "3", "4"],
        "max_cases": 4,
        "source": "docs/rules/checkout-pricing.md",
        "version": "1",
    }
    policy = json.dumps(
        {
            "authorized_domains": ["http://demo-booking%"],
            "mode": "SAFE_TEST",
            "budget": {"limit_units": 200, "approved_rules": [rule]},
            "redaction_policy_version": "v1",
            "policy_epoch": 1,
        }
    )
    for run_id, state, reason, finished in (
        (COMPLETED_RUN, "COMPLETED", None, "now()"),
        (CANCELLED_RUN, "CANCELLED", "USER_CANCELLED", "now()"),
    ):
        reason_sql = "null" if reason is None else f"'{reason}'"
        db.execute(
            text(
                f"""insert into runs
                    (id, project_id, target_url, objective, state, policy_snapshot,
                     budget_limit_units, termination_reason, finished_at)
                    values (cast(:id as uuid), :p, 'http://demo-booking/search',
                            'find defects', :state, cast(:pol as jsonb), 200,
                            {reason_sql}, {finished})"""
            ),
            {"id": run_id, "p": project_id, "state": state, "pol": policy},
        )

    db.execute(
        text(
            """insert into journeys (id, run_id, discovered_by, steps, routes, status)
               values (gen_random_uuid(), cast(:r as uuid), 'agent-1', '[]'::jsonb,
                       '["/search", "/results", "/checkout"]'::jsonb, 'TESTED')"""
        ),
        {"r": COMPLETED_RUN},
    )

    _finding(
        db,
        FINDING_CONFIRMED,
        COMPLETED_RUN,
        "Total is not recomputed after seat count changes",
        "CONFIRMED",
        "COMPLETE",
        True,
        "confirmed",
    )
    _finding(
        db,
        FINDING_UNVERIFIED,
        COMPLETED_RUN,
        "Promo code does not reduce the total",
        "UNVERIFIED",
        "INCOMPLETE",
        False,
        "unverified",
    )
    _finding(
        db,
        FINDING_WITHHELD,
        COMPLETED_RUN,
        "Withheld evidence finding",
        "CONFIRMED",
        "INCOMPLETE",
        False,
        "withheld",
    )
    _finding(
        db,
        FINDING_EXPIRED,
        COMPLETED_RUN,
        "Expired evidence finding",
        "UNVERIFIED",
        "INCOMPLETE",
        False,
        "expired",
    )
    _finding(
        db,
        FINDING_LOADFAIL,
        COMPLETED_RUN,
        "Evidence load failure finding",
        "UNVERIFIED",
        "INCOMPLETE",
        False,
        "loadfail",
    )
    _finding(
        db,
        FINDING_REJECTED,
        COMPLETED_RUN,
        "Invented total expectation rejected",
        "INCONCLUSIVE",
        "INCOMPLETE",
        False,
        "rejected",
        expectation_status="REJECTED",
        expectation_source={
            "id": "checkout-total-3-seats",
            "kind": "TEXT_CONTAINS",
            "target": "#total",
            "expected": "360.00",
            "source": "docs/rules/checkout-pricing.md",
            "version": "1",
        },
        assertion={"kind": "TEXT_CONTAINS", "target": "#total", "expected": "999.00"},
        verification_reason=(
            "assertion expects '999.00' but approved rule checkout-total-3-seats "
            "requires '360.00'"
        ),
    )

    screenshot = _artifact(db, store, COMPLETED_RUN, data=PNG)
    trace = _artifact(
        db,
        store,
        COMPLETED_RUN,
        kind="trace",
        content_type="application/json",
        data=(
            b'[{"tool": "navigate", "params": {"url": "http://demo-booking/checkout"}},'
            b' {"tool": "click", "params": {"ref": "#book"}}]'
        ),
    )
    action_log = _artifact(
        db,
        store,
        COMPLETED_RUN,
        kind="action_log",
        content_type="application/json",
        data=b'{"steps": []}',
    )
    for artifact_id, role in (
        (screenshot, "screenshot"),
        (trace, "trace"),
        (action_log, "action_log"),
    ):
        _link(db, FINDING_CONFIRMED, artifact_id, role)
    db.execute(
        text(
            """insert into verification_attempts
               (id, finding_id, attempt_no, outcome, assertion_results, finished_at)
               values (gen_random_uuid(), cast(:f as uuid), 1, 'REPRODUCED', '{}'::jsonb, now()),
                      (gen_random_uuid(), cast(:f as uuid), 2, 'REPRODUCED', '{}'::jsonb, now())"""
        ),
        {"f": FINDING_CONFIRMED},
    )
    db.execute(
        text(
            """insert into run_reports (id, run_id, version, status, snapshot, generated_at)
               values (gen_random_uuid(), cast(:r as uuid), 1, 'generated', cast(:s as jsonb), now())"""
        ),
        {
            "r": COMPLETED_RUN,
            "s": json.dumps(
                {
                    "run_id": COMPLETED_RUN,
                    "state": "COMPLETED",
                    "termination_reason": None,
                    "partial": False,
                    "findings": [
                        {
                            "id": FINDING_CONFIRMED,
                            "verification_status": "CONFIRMED",
                            "evidence_completeness": "COMPLETE",
                            "release_eligible": True,
                            "expectation_status": "VALIDATED",
                        }
                    ],
                }
            ),
        },
    )

    def _attempt(status, actual, expected):
        return {
            "status": status,
            "measurement": {
                "kind": "NUMERIC_EQUALS",
                "target": "#total",
                "expected": expected,
                "actual": actual,
                "outcome": "MET" if status == "passed" else "VIOLATED",
            },
        }

    comparison_cases = []
    for quantity, expected in (
        ("1", "120.00"),
        ("2", "240.00"),
        ("3", "360.00"),
        ("4", "480.00"),
    ):
        candidate = [_attempt("passed", expected, expected)] * 2
        if quantity == "4":
            candidate = [_attempt("assertion_failed", "120.00", expected)] * 2
        comparison_cases.append(
            {
                "case_id": f"checkout-fare:q={quantity}",
                "quantity": quantity,
                "expected": expected,
                "test_sha256": "a" * 64,
                "evidence_ids": [f"measurement:q{quantity}:candidate:1"],
                "attempts": {
                    "candidate": candidate,
                    "reference": [_attempt("passed", expected, expected)] * 2,
                },
            }
        )
    comparison_payload = {
        "version": 1,
        "rule": rule,
        "candidate_build": {
            "id": "candidate-defective",
            "target_url": "http://localhost:3011",
        },
        "reference_build": {
            "id": "reference-clean",
            "target_url": "http://localhost:3012",
        },
        "environment": {"browser": "chromium", "timezone": "Asia/Kolkata"},
        "required_case_ids": [f"checkout-fare:q={q}" for q in ("1", "2", "3", "4")],
        "cases": comparison_cases,
        "decision": "BLOCK",
    }
    report_id = db.scalar(
        text("select id from run_reports where run_id=cast(:r as uuid) limit 1"),
        {"r": COMPLETED_RUN},
    )
    db.execute(
        text(
            """insert into comparisons
               (id, run_id, original_report_id, version, decision, payload)
               values (gen_random_uuid(), cast(:r as uuid), :rep, 1, 'BLOCK',
                       cast(:p as jsonb))"""
        ),
        {"r": COMPLETED_RUN, "rep": report_id, "p": json.dumps(comparison_payload)},
    )

    withheld = _artifact(
        db, store, COMPLETED_RUN, key="runs/web-e2e/withheld.png", redaction="WITHHELD"
    )
    _link(db, FINDING_WITHHELD, withheld, "screenshot")

    expired = _artifact(
        db,
        store,
        COMPLETED_RUN,
        data=PNG,
        expires_sql="now() - interval '1 day'",
    )
    _link(db, FINDING_EXPIRED, expired, "screenshot")

    loadfail = _artifact(
        db, store, COMPLETED_RUN, key="runs/web-e2e/missing.png", data=None
    )
    _link(db, FINDING_LOADFAIL, loadfail, "screenshot")

    raw_session = create_session(db, user_id)
    return raw_session


def main() -> None:
    from artifacts.storage import MinioArtifactStore
    from db.models import Base

    engine = create_engine(os.environ["DATABASE_URL"])
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    store = MinioArtifactStore()
    with Session() as db:
        raw_session = seed(db, store)
        db.commit()

    state_path = ROOT / "apps" / "web" / ".playwright" / "state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps(
            {
                "cookies": [
                    {
                        "name": "sentinel_session",
                        "value": raw_session,
                        "domain": "localhost",
                        "path": "/",
                        "expires": -1,
                        "httpOnly": True,
                        "secure": False,
                        "sameSite": "Lax",
                    },
                    {
                        "name": "sentinel_csrf",
                        "value": CSRF_TOKEN,
                        "domain": "localhost",
                        "path": "/",
                        "expires": -1,
                        "httpOnly": False,
                        "secure": False,
                        "sameSite": "Lax",
                    },
                ],
                "origins": [],
            }
        )
    )
    engine.dispose()
    print("seeded web e2e data")


if __name__ == "__main__":
    main()
