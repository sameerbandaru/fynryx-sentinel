import hashlib
import json

from sqlalchemy import text

from runtime.journeys import assert_lease


def _value(value) -> str:
    return value.value if hasattr(value, "value") else str(value)


def fingerprint(candidate) -> str:
    material = "|".join(
        [
            ",".join(sorted(candidate.routes)),
            _value(candidate.category),
            _value(candidate.assertion.kind),
            candidate.assertion.target,
            candidate.assertion.expected,
            candidate.failure_signature,
        ]
    )
    return hashlib.sha256(material.encode()).hexdigest()


def emit_candidate(db, lease, candidate):
    """Persist a candidate finding. Returns its id (the existing id on duplicate)."""
    assert_lease(db, lease)
    return db.execute(
        text(
            """insert into findings
               (id, run_id, fingerprint, category, title, severity, confidence,
                verification_status, evidence_completeness, release_eligible,
                expected, actual, routes, elements, failure_signature, assertion)
               values (gen_random_uuid(), :run, :fp, :cat, :title, :sev, :conf,
                       'UNVERIFIED', 'INCOMPLETE', false, :exp, :act,
                       cast(:routes as jsonb), cast(:els as jsonb), :sig,
                       cast(:assertion as jsonb))
               on conflict (run_id, fingerprint)
               do update set fingerprint=excluded.fingerprint
               returning id"""
        ),
        {
            "run": lease.run_id,
            "fp": fingerprint(candidate),
            "cat": _value(candidate.category),
            "title": candidate.title,
            "sev": "medium",
            "conf": 0.5,
            "exp": candidate.expected,
            "act": candidate.actual,
            "routes": json.dumps(candidate.routes),
            "els": json.dumps([candidate.assertion.target]),
            "sig": candidate.failure_signature,
            "assertion": json.dumps(candidate.assertion.model_dump(mode="json")),
        },
    ).scalar()
