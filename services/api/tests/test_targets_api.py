def test_targets_requires_authentication(client):
    assert client.get("/targets").status_code == 401


def test_targets_lists_authorized_targets_with_status(auth_client, seeded_target, expired_target):
    response = auth_client.get("/targets")
    assert response.status_code == 200
    items = response.json()
    by_pattern = {item["url_pattern"]: item for item in items}
    active = by_pattern["http://demo-booking%"]
    assert active["mode"] == "SAFE_TEST"
    assert active["valid"] is True
    assert active["status"] == "ACTIVE"
    assert active["approved_by"] == "test"
    assert active["approved_at"] is not None

    expired = by_pattern["http://expired.example%"]
    assert expired["valid"] is False
    assert expired["status"] == "EXPIRED"


def test_targets_reports_revoked_and_inactive(auth_client, db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'default') returning id"
    )
    db.execute(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at,
            revoked_at, revoked_by)
           values (gen_random_uuid(), :p, 'http://revoked.example%', 'OBSERVE', true,
                   'test', now(), now(), 'admin')""",
        {"p": project_id},
    )
    db.execute(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at)
           values (gen_random_uuid(), :p, 'http://inactive.example%', 'OBSERVE', false,
                   'test', now())""",
        {"p": project_id},
    )
    db.commit()
    items = {item["url_pattern"]: item for item in auth_client.get("/targets").json()}
    assert items["http://revoked.example%"]["status"] == "REVOKED"
    assert items["http://revoked.example%"]["valid"] is False
    assert items["http://inactive.example%"]["status"] == "INACTIVE"
    assert items["http://inactive.example%"]["valid"] is False
