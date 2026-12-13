from fastapi.testclient import TestClient

from main import app


def test_auth_verify_accepts_valid_session(client):
    client.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    response = client.get("/auth/verify")
    assert response.status_code == 200
    assert response.json()["user_id"]


def test_auth_verify_rejects_missing_session(client):
    assert client.get("/auth/verify").status_code == 401


def test_admin_revokes_another_users_sessions(client, db):
    member = TestClient(app, base_url="https://testserver")
    member.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    assert member.get("/runs").status_code == 200

    admin = TestClient(app, base_url="https://testserver")
    login = admin.post(
        "/auth/login", json={"email": "admin@fynryx.dev", "password": "secret"}
    )
    admin.headers["x-csrf-token"] = login.json()["csrf_token"]
    member_id = db.scalar("select id from users where email='a@fynryx.dev'")
    response = admin.post(f"/auth/users/{member_id}/revoke")
    assert response.status_code == 200

    assert member.get("/runs").status_code == 401


def test_non_admin_cannot_revoke_other_sessions(client, db):
    login = client.post(
        "/auth/login", json={"email": "a@fynryx.dev", "password": "secret"}
    )
    client.headers["x-csrf-token"] = login.json()["csrf_token"]
    admin_id = db.scalar("select id from users where email='admin@fynryx.dev'")
    response = client.post(f"/auth/users/{admin_id}/revoke")
    assert response.status_code == 403
