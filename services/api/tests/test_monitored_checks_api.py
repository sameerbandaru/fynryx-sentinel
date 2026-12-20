import json

import services.monitored_checks as monitored_checks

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
        "insert into projects (id, name) values (gen_random_uuid(), 'mon') returning id"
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
           values (gen_random_uuid(), :r, 'fp', 'FUNCTIONAL', 'Total wrong',
                   'medium', 0.5, 'CONFIRMED', 'COMPLETE', true, 'e', 'a',
                   '["/checkout"]'::jsonb, '["#total"]'::jsonb, 'sig',
                   '{"kind":"NUMERIC_EQUALS","target":"#total","expected":"360.00"}'::jsonb,
                   'VALIDATED')
           returning id""",
        {"r": run_id},
    )
    candidate_id = db.scalar(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at)
           values (gen_random_uuid(), :p, 'http://localhost:3011', 'SAFE_TEST', true,
                   'test', now()) returning id""",
        {"p": project_id},
    )
    reference_id = db.scalar(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at)
           values (gen_random_uuid(), :p, 'http://localhost:3012', 'SAFE_TEST', true,
                   'test', now()) returning id""",
        {"p": project_id},
    )
    db.commit()
    return run_id, finding_id, candidate_id, reference_id


def _runner(outcomes):
    """outcomes: list of booleans, True = defect present on 4 seats."""
    state = {"index": 0}

    def runner(test_path, candidate_url, reference_url):
        quantity = test_path.name.split("-q")[-1].split(".")[0]
        expected = str(int(quantity) * 120) + ".00"
        defect = outcomes[min(state["index"], len(outcomes) - 1)]
        state["index"] += 1
        if defect and quantity == "4":
            candidate = [
                _attempt("assertion_failed", "120.00", expected),
                _attempt("assertion_failed", "120.00", expected),
            ]
        else:
            candidate = [
                _attempt("passed", expected, expected),
                _attempt("passed", expected, expected),
            ]
        return {
            "candidate_runs": candidate,
            "reference_runs": [
                _attempt("passed", expected, expected),
                _attempt("passed", expected, expected),
            ],
        }

    return runner


def test_monitored_check_lifecycle_reopens_same_issue_without_model_key(
    auth_client, db, monkeypatch
):
    run_id, finding_id, candidate_id, reference_id = _seed(db)
    created = auth_client.post(
        f"/findings/{finding_id}/monitored-checks",
        json={
            "name": "Checkout fare",
            "owner": "release@example.com",
            "rule_id": "checkout-fare",
            "candidate_target_id": str(candidate_id),
            "reference_target_id": str(reference_id),
        },
    )
    assert created.status_code == 201, created.text
    check = created.json()
    assert check["status"] == "open"
    assert check["owner"] == "release@example.com"

    # First run: defect present -> open.
    monkeypatch.setattr(monitored_checks, "_default_runner", _runner([True]))
    first = auth_client.post(f"/monitored-checks/{check['id']}/run").json()
    assert first["status"] == "open"
    first_failure = first["first_failure_at"]
    assert first_failure is not None
    assert first["last_result"]["decision"] == "DEFECT"

    # Fixed run: passing, last_pass_at set, no model/provider needed.
    monkeypatch.setattr(monitored_checks, "_default_runner", _runner([False]))
    fixed = auth_client.post(f"/monitored-checks/{check['id']}/run").json()
    assert fixed["id"] == check["id"]
    assert fixed["status"] == "passing"
    assert fixed["last_pass_at"] is not None
    assert fixed["first_failure_at"] == first_failure
    assert fixed["recurrence_count"] == 0

    # Reintroduced defect reopens the same check and preserves history.
    monkeypatch.setattr(monitored_checks, "_default_runner", _runner([True]))
    reopened = auth_client.post(f"/monitored-checks/{check['id']}/run").json()
    assert reopened["id"] == check["id"]
    assert reopened["status"] == "open"
    assert reopened["first_failure_at"] == first_failure
    assert reopened["recurrence_count"] == 1

    listed = auth_client.get("/monitored-checks").json()
    assert len(listed) == 1
    assert listed[0]["id"] == check["id"]
    assert listed[0]["recurrence_count"] == 1
