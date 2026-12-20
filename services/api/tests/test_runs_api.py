def test_run_requires_authorized_target(auth_client):
    r = auth_client.post("/runs", json={"target_url": "https://evil.example", "objective": "test"})
    assert r.status_code == 422


def test_run_snapshots_policy_and_enqueues_once(auth_client, seeded_target, db):
    r = auth_client.post(
        "/runs",
        json={"target_url": seeded_target.url, "objective": "find defects"},
    )
    assert r.status_code == 201
    run = r.json()
    assert run["state"] == "QUEUED"
    assert run["policy_snapshot"]["mode"] == "SAFE_TEST"
    assert (
        db.scalar(
            "select count(*) from outbox where aggregate_id=:id",
            {"id": run["id"]},
        )
        == 1
    )


def test_expired_authorization_is_rejected(auth_client, expired_target):
    r = auth_client.post(
        "/runs",
        json={"target_url": expired_target.url, "objective": "x"},
    )
    assert r.status_code == 403


def test_run_validates_mode_budget_and_objective(auth_client, seeded_target):
    invalid = [
        {"target_url": seeded_target.url, "objective": "x", "mode": "BOGUS"},
        {
            "target_url": seeded_target.url,
            "objective": "x",
            "budget": {"limit_units": 0},
        },
        {
            "target_url": seeded_target.url,
            "objective": "x",
            "budget": {"limit_units": "lots"},
        },
        {"target_url": seeded_target.url, "objective": "   "},
    ]
    for payload in invalid:
        assert auth_client.post("/runs", json=payload).status_code == 422

    response = auth_client.post(
        "/runs",
        json={
            "target_url": seeded_target.url,
            "objective": "observe mode",
            "mode": "OBSERVE",
            "budget": {"limit_units": 150},
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["policy_snapshot"]["mode"] == "OBSERVE"
    assert body["policy_snapshot"]["budget"] == {"limit_units": 150}
    assert body["objective"] == "observe mode"


def test_approved_rules_are_snapshotted_and_validated(auth_client, seeded_target):
    rule = {
        "id": "total-240",
        "kind": "NUMERIC_EQUALS",
        "target": "#total",
        "expected": "240.00",
        "source": "docs/rules/pricing.md",
        "version": "1",
    }
    response = auth_client.post(
        "/runs",
        json={
            "target_url": seeded_target.url,
            "objective": "check total",
            "approved_rules": [rule],
        },
    )
    assert response.status_code == 201
    assert response.json()["policy_snapshot"]["budget"]["approved_rules"] == [rule]

    invalid = [
        [{"kind": "HTTP_STATUS", "target": "/api", "expected": "200"}],
        [{"kind": "TEXT_CONTAINS", "target": "", "expected": "x"}],
        [{"kind": "TEXT_CONTAINS", "target": "#total"}],
        "not-a-list",
    ]
    for rules in invalid:
        assert (
            auth_client.post(
                "/runs",
                json={
                    "target_url": seeded_target.url,
                    "objective": "check total",
                    "approved_rules": rules,
                },
            ).status_code
            == 422
        )


def test_quantity_rule_is_validated_and_snapshotted(auth_client, seeded_target):
    rule = {
        "id": "checkout-fare",
        "kind": "QUANTITY_UNIT_FARE",
        "target_url": seeded_target.url,
        "route": "/search",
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
    response = auth_client.post(
        "/runs",
        json={
            "target_url": seeded_target.url,
            "objective": "check fare",
            "approved_rules": [rule],
        },
    )
    assert response.status_code == 201
    assert response.json()["policy_snapshot"]["budget"]["approved_rules"] == [rule]

    invalid = [
        dict(rule, route="/other"),
        dict(rule, target_url="https://evil.example/search"),
        dict(rule, options=["1", "1"]),
        dict(rule, options=["1", "2", "3", "4", "5"]),
        dict(rule, precision=9),
        dict(rule, promotion_condition="maybe"),
        dict(rule, unit_fare="-1"),
        [rule, rule],
    ]
    for rules in invalid:
        assert (
            auth_client.post(
                "/runs",
                json={
                    "target_url": seeded_target.url,
                    "objective": "check fare",
                    "approved_rules": rules,
                },
            ).status_code
            == 422
        )
