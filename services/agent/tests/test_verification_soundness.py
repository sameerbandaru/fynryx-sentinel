"""Soundness tests for the production verification worker.

Covers the controlled Chromium scenarios: wrong expectations, missing targets,
unsupported assertion kinds, reset failure, trace validation, and redelivery.
"""

import hashlib
import json

import pytest
from browser.interface import ActionResult, PageState
from fynryx_contracts import RunPolicySnapshot
from verifier.worker import verify_finding


class MemoryStore:
    def __init__(self, objects=None):
        self.objects = dict(objects or {})

    def get(self, key):
        return self.objects[key]


class _Context:
    def __init__(self, *, total="120.00", after_select=None, reset_error=None, action_error=None):
        self.url = "http://demo-booking/checkout"
        self.dom = {"total": total}
        self.after_select = after_select
        self.reset_error = reset_error
        self.action_error = action_error
        self.closed = False

    def reset_state(self, seed):
        if self.reset_error:
            raise RuntimeError(self.reset_error)
        return True

    def observe(self):
        return PageState(url=self.url, dom=dict(self.dom))

    def act(self, action):
        if self.action_error:
            return ActionResult(
                ok=False, action=action.model_dump(), state_hash="s", error=self.action_error
            )
        if action.tool == "select_option" and self.after_select is not None:
            self.dom["total"] = self.after_select
        return ActionResult(ok=True, action=action.model_dump(), state_hash="s")

    def close(self):
        self.closed = True


class _Engine:
    def __init__(self, factory):
        self.factory = factory
        self.calls = 0

    def open_context(self, policy):
        self.calls += 1
        return self.factory()


TRACE = [
    {
        "tool": "navigate",
        "params": {"url": "http://demo-booking/checkout"},
        "locator": {"strategy": "role_name", "role": "button", "name": "navigate"},
        "preconditions": {},
    },
    {
        "tool": "select_option",
        "params": {"ref": "Seats", "value": "2"},
        "locator": {"strategy": "role_name", "role": "combobox", "name": "Seats"},
        "preconditions": {},
    },
]


def _policy(rules=None):
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={"approved_rules": rules or []},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def _rule(kind="NUMERIC_EQUALS", target="#total", expected="240.00"):
    return {
        "id": "rule-1",
        "kind": kind,
        "target": target,
        "expected": expected,
        "source": "docs/rules/pricing.md",
        "version": "1",
    }


def _seed(db, lease, assertion, trace=TRACE):
    finding_id = db.scalar(
        """insert into findings
           (id, run_id, fingerprint, category, title, severity, confidence,
            verification_status, evidence_completeness, release_eligible,
            expected, actual, routes, elements, failure_signature, assertion)
           values (gen_random_uuid(), :r, gen_random_uuid()::text, 'FUNCTIONAL',
                   'Total wrong', 'medium', 0.5, 'UNVERIFIED', 'INCOMPLETE', false,
                   'expected', 'actual', '["/checkout"]'::jsonb,
                   '["#total"]'::jsonb, 'sig', cast(:a as jsonb))
           returning id""",
        {"r": lease.run_id, "a": json.dumps(assertion)},
    )
    data = json.dumps(trace).encode()
    artifact_id = db.scalar(
        """insert into artifacts
           (id, run_id, kind, content_type, storage_key, sha256, size,
            redaction_status, policy_version)
           values (gen_random_uuid(), :r, 'trace', 'application/json',
                   :k, :sha, :size, 'CLEAN', 'v1')
           returning id""",
        {
            "r": lease.run_id,
            "k": f"runs/{finding_id}/trace.json",
            "sha": hashlib.sha256(data).hexdigest(),
            "size": len(data),
        },
    )
    db.execute(
        """insert into finding_evidence (finding_id, artifact_id, role)
           values (cast(:f as uuid), cast(:a as uuid), 'trace')""",
        {"f": finding_id, "a": artifact_id},
    )
    db.commit()
    return finding_id, MemoryStore({f"runs/{finding_id}/trace.json": data})


def _assertion(kind="NUMERIC_EQUALS", target="#total", expected="240.00"):
    return {"kind": kind, "target": target, "expected": expected}


def _add_artifact(db, lease, finding_id, store, role, kind, content_type, data):
    key = f"runs/{finding_id}/{role}"
    artifact_id = db.scalar(
        """insert into artifacts
           (id, run_id, kind, content_type, storage_key, sha256, size,
            redaction_status, policy_version)
           values (gen_random_uuid(), :r, :kind, :ct, :k, :sha, :size, 'CLEAN', 'v1')
           returning id""",
        {
            "r": lease.run_id,
            "kind": kind,
            "ct": content_type,
            "k": key,
            "sha": hashlib.sha256(data).hexdigest(),
            "size": len(data),
        },
    )
    db.execute(
        """insert into finding_evidence (finding_id, artifact_id, role)
           values (cast(:f as uuid), cast(:a as uuid), :role)""",
        {"f": finding_id, "a": artifact_id, "role": role},
    )
    db.commit()
    store.objects[key] = data
    return key


def _row(db, finding_id):
    return db.execute(
        """select verification_status, expectation_status, release_eligible,
                  expectation_source, verification_reason
           from findings where id=:id""",
        {"id": finding_id},
    ).first()


def test_any_matching_approved_rule_can_validate_expected_value(db, budgeted_lease):
    finding_id, store = _seed(db, budgeted_lease, _assertion(expected="480.00"))
    engine = _Engine(lambda: _Context(total="120.00"))
    rules = [
        _rule(expected="240.00"),
        {"id": "rule-2", "kind": "NUMERIC_EQUALS", "target": "#total", "expected": "480.00"},
    ]
    status = verify_finding(
        db, budgeted_lease, finding_id, engine, _policy(rules), store
    )
    assert status.value == "CONFIRMED"
    assert _row(db, finding_id).expectation_status == "VALIDATED"


def test_stale_page_with_approved_rule_is_confirmed(db, budgeted_lease):
    finding_id, store = _seed(db, budgeted_lease, _assertion())
    engine = _Engine(lambda: _Context(total="120.00"))
    status = verify_finding(
        db, budgeted_lease, finding_id, engine, _policy([_rule()]), store
    )
    assert status.value == "CONFIRMED"
    row = _row(db, finding_id)
    assert row.expectation_status == "VALIDATED"
    attempts = db.execute(
        """select attempt_no, outcome, assertion_results
           from verification_attempts where finding_id=:f order by attempt_no""",
        {"f": finding_id},
    ).fetchall()
    assert [(a.attempt_no, a.outcome) for a in attempts] == [
        (1, "REPRODUCED"),
        (2, "REPRODUCED"),
    ]
    measured = attempts[0].assertion_results["assertion"]
    assert measured["outcome"] == "VIOLATED"
    assert measured["actual"] == "120.00"
    assert measured["expected"] == "240.00"
    assert attempts[0].assertion_results["expectation"]["status"] == "VALIDATED"


def test_correct_page_does_not_confirm(db, budgeted_lease):
    finding_id, store = _seed(db, budgeted_lease, _assertion())
    engine = _Engine(lambda: _Context(total="120.00", after_select="240.00"))
    status = verify_finding(
        db, budgeted_lease, finding_id, engine, _policy([_rule()]), store
    )
    assert status.value == "UNVERIFIED"
    row = _row(db, finding_id)
    assert row.expectation_status == "VALIDATED"
    attempts = db.execute(
        """select outcome, assertion_results from verification_attempts
           where finding_id=:f order by attempt_no""",
        {"f": finding_id},
    ).fetchall()
    assert [a.outcome for a in attempts] == ["NOT_REPRODUCED", "NOT_REPRODUCED"]
    assert attempts[0].assertion_results["assertion"]["actual"] == "240.00"
    assert attempts[0].assertion_results["assertion"]["outcome"] == "MET"


def test_invented_expectation_is_rejected(db, budgeted_lease):
    finding_id, store = _seed(db, budgeted_lease, _assertion(expected="999.00"))
    engine = _Engine(lambda: _Context(total="120.00", after_select="240.00"))
    status = verify_finding(
        db, budgeted_lease, finding_id, engine, _policy([_rule()]), store
    )
    assert status.value == "INCONCLUSIVE"
    row = _row(db, finding_id)
    assert row.expectation_status == "REJECTED"
    assert row.release_eligible is False
    assert "approved rule" in row.verification_reason


def test_missing_selector_is_inconclusive(db, budgeted_lease):
    assertion = _assertion(kind="TEXT_CONTAINS", target="#missing", expected="240.00")
    finding_id, store = _seed(db, budgeted_lease, assertion)
    engine = _Engine(lambda: _Context(total="120.00"))
    status = verify_finding(
        db,
        budgeted_lease,
        finding_id,
        engine,
        _policy([_rule(kind="TEXT_CONTAINS", target="#missing")]),
        store,
    )
    assert status.value == "INCONCLUSIVE"
    attempts = db.execute(
        """select outcome, assertion_results from verification_attempts
           where finding_id=:f order by attempt_no""",
        {"f": finding_id},
    ).fetchall()
    assert [a.outcome for a in attempts] == ["EXECUTION_FAILED", "EXECUTION_FAILED"]
    measured = attempts[0].assertion_results["assertion"]
    assert measured["outcome"] == "NOT_EVALUABLE"
    assert "target not found" in measured["reason"]


@pytest.mark.parametrize("kind", ["HTTP_STATUS", "CONSOLE_ERROR", "RESPONSE_BODY_CONTAINS"])
def test_unsupported_assertion_kinds_are_inconclusive(db, budgeted_lease, kind):
    assertion = _assertion(kind=kind, target="/api", expected="200")
    finding_id, store = _seed(db, budgeted_lease, assertion)
    engine = _Engine(lambda: _Context(total="120.00"))
    status = verify_finding(db, budgeted_lease, finding_id, engine, _policy([]), store)
    assert status.value == "INCONCLUSIVE"
    attempts = db.execute(
        """select outcome, assertion_results from verification_attempts
           where finding_id=:f order by attempt_no""",
        {"f": finding_id},
    ).fetchall()
    assert [a.outcome for a in attempts] == ["EXECUTION_FAILED", "EXECUTION_FAILED"]
    assert "unsupported assertion kind" in attempts[0].assertion_results["assertion"]["reason"]


def test_numeric_equality_is_not_substring_matching(db, budgeted_lease):
    finding_id, store = _seed(db, budgeted_lease, _assertion())
    engine = _Engine(lambda: _Context(total="1240.00"))
    status = verify_finding(
        db, budgeted_lease, finding_id, engine, _policy([_rule()]), store
    )
    assert status.value == "CONFIRMED"


def test_reset_failure_is_inconclusive(db, budgeted_lease):
    finding_id, store = _seed(db, budgeted_lease, _assertion())
    engine = _Engine(
        lambda: _Context(total="120.00", reset_error="state reset failed: HTTP 500")
    )
    status = verify_finding(
        db, budgeted_lease, finding_id, engine, _policy([_rule()]), store
    )
    assert status.value == "INCONCLUSIVE"
    row = _row(db, finding_id)
    assert "state reset failed" in row.verification_reason


def test_unsupported_trace_action_is_rejected(db, budgeted_lease):
    finding_id, store = _seed(
        db,
        budgeted_lease,
        _assertion(),
        trace=[{"tool": "eval", "params": {}, "preconditions": {}}],
    )
    engine = _Engine(lambda: _Context(total="120.00"))
    status = verify_finding(
        db, budgeted_lease, finding_id, engine, _policy([_rule()]), store
    )
    assert status.value == "INCONCLUSIVE"
    assert engine.calls == 0
    assert "unsupported tool" in _row(db, finding_id).verification_reason


def test_unreviewed_expectation_cannot_be_release_eligible(db, budgeted_lease):
    finding_id, store = _seed(db, budgeted_lease, _assertion())
    engine = _Engine(lambda: _Context(total="120.00"))
    status = verify_finding(db, budgeted_lease, finding_id, engine, _policy([]), store)
    assert status.value == "CONFIRMED"
    row = _row(db, finding_id)
    assert row.expectation_status == "UNREVIEWED"
    assert row.release_eligible is False
    assert "no approved expectation rule" in row.verification_reason


def test_corrupt_evidence_prevents_release_eligibility(db, budgeted_lease):
    finding_id, store = _seed(db, budgeted_lease, _assertion())
    _add_artifact(
        db, budgeted_lease, finding_id, store, "screenshot", "screenshot", "image/png", b"png"
    )
    _add_artifact(
        db,
        budgeted_lease,
        finding_id,
        store,
        "action_log",
        "action_log",
        "application/json",
        b'{"steps": []}',
    )
    engine = _Engine(lambda: _Context(total="120.00"))
    status = verify_finding(
        db, budgeted_lease, finding_id, engine, _policy([_rule()]), store
    )
    assert status.value == "CONFIRMED"
    row = _row(db, finding_id)
    assert row.release_eligible is True

    store.objects[f"runs/{finding_id}/screenshot"] = b"tampered"
    verify_finding(db, budgeted_lease, finding_id, engine, _policy([_rule()]), store)
    row = _row(db, finding_id)
    assert row.release_eligible is False


def test_quantity_rule_missing_readback_cannot_block(db, budgeted_lease):
    finding_id, store = _seed(
        db,
        budgeted_lease,
        _assertion(expected="360.00"),
        trace=[
            {
                "tool": "navigate",
                "params": {"url": "http://demo-booking/checkout"},
                "locator": {"strategy": "role_name", "role": "button", "name": "navigate"},
                "preconditions": {},
            }
        ],
    )
    rule = {
        "id": "checkout-fare",
        "kind": "QUANTITY_UNIT_FARE",
        "target_url": "http://demo-booking/checkout",
        "route": "/checkout",
        "quantity_control": "Seats",
        "result_target": "#total",
        "unit_fare": "120.00",
        "precision": 2,
        "promotion_condition": "none",
        "options": ["1", "2", "3", "4"],
        "max_cases": 4,
        "source": "test",
        "version": "1",
    }
    engine = _Engine(lambda: _Context(total="360.00"))
    status = verify_finding(
        db, budgeted_lease, finding_id, engine, _policy([rule]), store
    )
    assert status.value == "INCONCLUSIVE"
    row = _row(db, finding_id)
    assert row.expectation_status == "REJECTED"
    assert row.release_eligible is False
    assert "quantity readback missing" in row.verification_reason


def test_redelivery_reuses_stored_attempts(db, budgeted_lease):
    finding_id, store = _seed(db, budgeted_lease, _assertion())
    first_engine = _Engine(lambda: _Context(total="120.00"))
    assert (
        verify_finding(
            db, budgeted_lease, finding_id, first_engine, _policy([_rule()]), store
        ).value
        == "CONFIRMED"
    )
    before = db.execute(
        """select attempt_no, outcome, assertion_results from verification_attempts
           where finding_id=:f order by attempt_no""",
        {"f": finding_id},
    ).fetchall()
    second_engine = _Engine(lambda: _Context(total="240.00"))
    status = verify_finding(
        db, budgeted_lease, finding_id, second_engine, _policy([_rule()]), store
    )
    assert status.value == "CONFIRMED"
    assert second_engine.calls == 0
    after = db.execute(
        """select attempt_no, outcome, assertion_results from verification_attempts
           where finding_id=:f order by attempt_no""",
        {"f": finding_id},
    ).fetchall()
    assert [(a.attempt_no, a.outcome) for a in before] == [
        (a.attempt_no, a.outcome) for a in after
    ]
    assert before[0].assertion_results == after[0].assertion_results
