import json

import services.fix_verification as fix_verification

RULE = {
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
    "source": "docs/rules/checkout.md",
    "version": "1",
}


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


def _seed(db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'fix') returning id"
    )
    policy = {
        "authorized_domains": ["http://localhost:3011%"],
        "mode": "SAFE_TEST",
        "budget": {"limit_units": 200, "approved_rules": [RULE]},
        "redaction_policy_version": "v1",
        "policy_epoch": 1,
    }
    run_id = db.scalar(
        """insert into runs
           (id, project_id, target_url, objective, state, policy_snapshot,
            budget_limit_units)
           values (gen_random_uuid(), :p, 'http://localhost:3011/checkout', 'check',
                   'COMPLETED', cast(:pol as jsonb), 200)
           returning id""",
        {"p": project_id, "pol": json.dumps(policy)},
    )
    finding_id = db.scalar(
        """insert into findings
           (id, run_id, fingerprint, category, title, severity, confidence,
            verification_status, evidence_completeness, release_eligible,
            expected, actual, routes, elements, failure_signature, assertion,
            expectation_status)
           values (gen_random_uuid(), :r, 'fp', 'FUNCTIONAL', 'Checkout total wrong',
                   'medium', 0.5, 'CONFIRMED', 'COMPLETE', true,
                   '3 seats cost 360.00', 'total stayed 120.00', '["/checkout"]'::jsonb,
                   '["#total"]'::jsonb, 'sig',
                   '{"kind":"NUMERIC_EQUALS","target":"#total","expected":"360.00"}'::jsonb,
                   'VALIDATED')
           returning id""",
        {"r": run_id},
    )
    candidate_id = db.scalar(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at)
           values (gen_random_uuid(), :p, 'http://localhost:3011', 'SAFE_TEST', true,
                   'test', now())
           returning id""",
        {"p": project_id},
    )
    reference_id = db.scalar(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at)
           values (gen_random_uuid(), :p, 'http://localhost:3012', 'SAFE_TEST', true,
                   'test', now())
           returning id""",
        {"p": project_id},
    )
    expired_id = db.scalar(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at, expires_at)
           values (gen_random_uuid(), :p, 'http://localhost:3013', 'SAFE_TEST', true,
                   'test', now(), now() - interval '1 day')
           returning id""",
        {"p": project_id},
    )
    db.commit()
    return run_id, finding_id, candidate_id, reference_id, expired_id


def _fake_runner(partial=True):
    calls = []

    def runner(test_path, candidate_url, reference_url):
        code = test_path.read_text(encoding="utf-8")
        quantity = "4" if "q4.spec.ts" in test_path.name else test_path.name.split("-q")[-1].split(".")[0]
        expected = str(int(quantity) * 120) + ".00"
        calls.append((test_path.name, candidate_url, reference_url, quantity))
        if partial and quantity == "4":
            candidate = [
                _attempt("assertion_failed", "120.00", expected),
                _attempt("assertion_failed", "120.00", expected),
            ]
        else:
            candidate = [
                _attempt("passed", expected, expected),
                _attempt("passed", expected, expected),
            ]
        reference = [
            _attempt("passed", expected, expected),
            _attempt("passed", expected, expected),
        ]
        return {
            "decision": "REGRESSION" if partial and quantity == "4" else "BOTH_PASS",
            "candidate_runs": candidate,
            "reference_runs": reference,
            "test_sha256": "x",
            "assertion": json.loads(code.split("// SENTINEL_ASSERTION: ")[1].splitlines()[0]),
        }

    return runner, calls


def test_approved_rules_preview_and_start_fix_comparison(
    auth_client, db, monkeypatch
):
    run_id, finding_id, candidate_id, reference_id, _ = _seed(db)
    rules = auth_client.get(f"/runs/{run_id}/approved-rules")
    assert rules.status_code == 200
    body = rules.json()
    assert body[0]["id"] == "checkout-fare"
    assert [case["expected"] for case in body[0]["cases"]] == [
        "120.00",
        "240.00",
        "360.00",
        "480.00",
    ]

    runner, calls = _fake_runner(partial=True)
    monkeypatch.setattr(fix_verification, "_default_runner", runner)
    response = auth_client.post(
        f"/findings/{finding_id}/fix-comparisons",
        json={
            "rule_id": "checkout-fare",
            "candidate_target_id": str(candidate_id),
            "reference_target_id": str(reference_id),
        },
    )
    assert response.status_code == 201, response.text
    comparison = response.json()
    assert comparison["decision"] == "BLOCK"
    assert len(calls) == 4
    assert all(call[1] == "http://localhost:3011" for call in calls)
    assert all(call[2] == "http://localhost:3012" for call in calls)
    payload = comparison["payload"]
    assert len(payload["required_case_ids"]) == 4
    q4 = next(case for case in payload["cases"] if case["case_id"].endswith("q=4"))
    assert [a["status"] for a in q4["attempts"]["candidate"]] == [
        "assertion_failed",
        "assertion_failed",
    ]
    assert q4["attempts"]["candidate"][0]["measurement"]["actual"] == "120.00"
    assert q4["attempts"]["candidate"][0]["measurement"]["expected"] == "480.00"
    assert q4["test_sha256"]
    assert q4["evidence_ids"]

    listed = auth_client.get(f"/runs/{run_id}/comparisons").json()
    assert len(listed) == 1
    assert listed[0]["decision"] == "BLOCK"


def test_fix_comparison_blocks_expired_target_and_missing_rule(
    auth_client, db, monkeypatch
):
    run_id, finding_id, candidate_id, reference_id, expired_id = _seed(db)
    runner, calls = _fake_runner(partial=False)
    monkeypatch.setattr(fix_verification, "_default_runner", runner)
    expired = auth_client.post(
        f"/findings/{finding_id}/fix-comparisons",
        json={
            "rule_id": "checkout-fare",
            "candidate_target_id": str(candidate_id),
            "reference_target_id": str(expired_id),
        },
    )
    assert expired.status_code == 403
    assert calls == []

    missing = auth_client.post(
        f"/findings/{finding_id}/fix-comparisons",
        json={
            "rule_id": "does-not-exist",
            "candidate_target_id": str(candidate_id),
            "reference_target_id": str(reference_id),
        },
    )
    assert missing.status_code == 422
    assert "reviewed rule not found" in missing.text

    same = auth_client.post(
        f"/findings/{finding_id}/fix-comparisons",
        json={
            "rule_id": "checkout-fare",
            "candidate_target_id": str(candidate_id),
            "reference_target_id": str(candidate_id),
        },
    )
    assert same.status_code == 422
    assert calls == []
