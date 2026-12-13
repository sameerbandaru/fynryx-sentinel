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
