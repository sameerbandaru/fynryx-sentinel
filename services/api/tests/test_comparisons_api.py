HASH = "b" * 64
RULE = {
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


def _payload(partial=False, fixed=False):
    cases = []
    for quantity, expected in (
        ("1", "120.00"),
        ("2", "240.00"),
        ("3", "360.00"),
        ("4", "480.00"),
    ):
        candidate = [_attempt("passed", expected, expected)] * 2
        if partial and quantity == "4":
            candidate = [_attempt("assertion_failed", "120.00", expected)] * 2
        reference = [_attempt("passed", expected, expected)] * 2
        if fixed and quantity == "4":
            reference = [_attempt("assertion_failed", "120.00", expected)] * 2
        cases.append(
            {
                "case_id": f"checkout-fare:q={quantity}",
                "expected": expected,
                "test_sha256": HASH,
                "evidence_ids": [f"ev-{quantity}"],
                "attempts": {"candidate": candidate, "reference": reference},
            }
        )
    return {
        "version": 1,
        "rule": RULE,
        "candidate_build": {"id": "candidate", "target_url": "http://demo-booking"},
        "reference_build": {"id": "reference", "target_url": "http://demo-booking"},
        "environment": {"browser": "chromium"},
        "required_case_ids": [f"checkout-fare:q={q}" for q in ("1", "2", "3", "4")],
        "cases": cases,
    }


def _run(db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'cmp') returning id"
    )
    run_id = db.scalar(
        """insert into runs (id, project_id, target_url, objective, state, policy_snapshot)
           values (gen_random_uuid(), :p, 'http://demo-booking', 'test', 'COMPLETED',
                   '{}'::jsonb)
           returning id""",
        {"p": project_id},
    )
    db.commit()
    return run_id


def test_comparisons_api_persists_versions_and_links_fix_history(auth_client, db):
    run_id = _run(db)
    first = auth_client.post(
        f"/runs/{run_id}/comparisons",
        json={"payload": _payload(partial=True)},
    )
    assert first.status_code == 201
    original = first.json()
    assert original["decision"] == "BLOCK"
    assert original["version"] == 1

    fixed = auth_client.post(
        f"/runs/{run_id}/comparisons",
        json={
            "payload": _payload(fixed=True),
            "parent_comparison_id": original["id"],
        },
    )
    assert fixed.status_code == 201
    linked = fixed.json()
    assert linked["decision"] == "FIX_VERIFIED"
    assert linked["parent_comparison_id"] == original["id"]
    assert linked["version"] == 2

    listed = auth_client.get(f"/runs/{run_id}/comparisons").json()
    assert [item["version"] for item in listed] == [1, 2]
    assert listed[0]["payload"] == original["payload"]
    assert listed[0]["decision"] == "BLOCK"


def test_comparisons_api_rejects_invalid_payload(auth_client, db):
    run_id = _run(db)
    bad = _payload()
    bad["cases"] = bad["cases"][:3]
    response = auth_client.post(
        f"/runs/{run_id}/comparisons", json={"payload": bad}
    )
    assert response.status_code == 422
    assert "required case results missing" in response.text
    assert (
        auth_client.post(
            "/runs/00000000-0000-0000-0000-000000000000/comparisons",
            json={"payload": _payload()},
        ).status_code
        == 404
    )
