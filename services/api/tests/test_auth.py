def test_password_hash_roundtrip():
    from auth.passwords import hash_password, verify_password

    h = hash_password("correct horse battery staple")
    assert verify_password("correct horse battery staple", h)
    assert not verify_password("wrong", h)


def test_session_cookie_flags(client):
    r = client.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie


def test_state_changing_request_requires_csrf(client):
    client.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    r = client.post("/runs", json={})
    assert r.status_code == 403


def test_logout_revokes_server_side_session(client):
    client.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    client.post("/auth/logout")
    assert client.get("/runs").status_code == 401
