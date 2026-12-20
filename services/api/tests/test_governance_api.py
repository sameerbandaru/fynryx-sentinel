from auth.passwords import hash_password
from fastapi.testclient import TestClient
from main import app


def _user(db, email, role="member"):
    db.execute(
        """insert into users (id, email, password_hash, role)
           values (gen_random_uuid(), :e, :h, :r)""",
        {"e": email, "h": hash_password("secret"), "r": role},
    )
    db.commit()
    return db.scalar("select id from users where email=:e", {"e": email})


def _project(db, name):
    db.execute(
        "insert into projects (id, name) values (gen_random_uuid(), :n)",
        {"n": name},
    )
    db.commit()
    return db.scalar("select id from projects where name=:n", {"n": name})


def _member(db, project_id, user_id, role):
    db.execute(
        """insert into project_members (id, project_id, user_id, role)
           values (gen_random_uuid(), :p, :u, :r)""",
        {"p": project_id, "u": user_id, "r": role},
    )
    db.commit()


def _login(email):
    client = TestClient(app, base_url="https://testserver")
    response = client.post(
        "/auth/login", json={"email": email, "password": "secret"}
    )
    assert response.status_code == 200, response.text
    client.headers["x-csrf-token"] = response.json()["csrf_token"]
    return client


def _run(db, project_id, label="run"):
    return db.scalar(
        """insert into runs (id, project_id, target_url, objective, state, policy_snapshot)
           values (gen_random_uuid(), :p, 'http://demo-booking/search', :o, 'COMPLETED',
                   '{}'::jsonb)
           returning id""",
        {"p": project_id, "o": label},
    )


def test_two_projects_are_isolated_by_project_scope(db):
    p1 = _project(db, "project-one")
    p2 = _project(db, "project-two")
    u1 = _user(db, "approver1@example.com")
    u2 = _user(db, "viewer2@example.com")
    _member(db, p1, u1, "approver")
    _member(db, p2, u2, "viewer")
    db.execute(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at)
           values (gen_random_uuid(), :p1, 'http://p1.example', 'SAFE_TEST', true, 't', now()),
                  (gen_random_uuid(), :p2, 'http://p2.example', 'SAFE_TEST', true, 't', now())""",
        {"p1": p1, "p2": p2},
    )
    run1 = _run(db, p1, "run-one")
    run2 = _run(db, p2, "run-two")
    finding1 = db.scalar(
        """insert into findings
           (id, run_id, fingerprint, category, title, severity, confidence,
            verification_status, evidence_completeness, release_eligible,
            expected, actual, routes, elements, failure_signature)
           values (gen_random_uuid(), :r, 'fp', 'FUNCTIONAL', 'P1 finding', 'medium',
                   0.5, 'UNVERIFIED', 'INCOMPLETE', false, 'e', 'a', '[]'::jsonb,
                   '[]'::jsonb, 'sig')
           returning id""",
        {"r": run1},
    )
    artifact1 = db.scalar(
        """insert into artifacts
           (id, run_id, kind, content_type, storage_key, sha256, size,
            redaction_status, policy_version)
           values (gen_random_uuid(), :r, 'screenshot', 'image/png', 'runs/p1.png',
                   'abc', 1, 'CLEAN', 'v1')
           returning id""",
        {"r": run1},
    )
    db.commit()

    c1 = _login("approver1@example.com")
    c1.headers["x-project-id"] = str(p1)
    assert [r["objective"] for r in c1.get("/runs").json()] == ["run-one"]
    assert [t["url_pattern"] for t in c1.get("/targets").json()] == ["http://p1.example"]
    assert c1.get(f"/runs/{run1}").status_code == 200
    assert c1.get(f"/runs/{run2}").status_code == 404
    assert c1.get(f"/findings/{finding1}").status_code == 200
    assert c1.get(f"/artifacts/{artifact1}/url").status_code in {200, 410}

    c2 = _login("viewer2@example.com")
    c2.headers["x-project-id"] = str(p2)
    assert [r["objective"] for r in c2.get("/runs").json()] == ["run-two"]
    assert [t["url_pattern"] for t in c2.get("/targets").json()] == ["http://p2.example"]
    assert c2.get(f"/runs/{run1}").status_code == 404
    assert c2.get(f"/findings/{finding1}").status_code == 404
    assert c2.get(f"/artifacts/{artifact1}/url").status_code == 404
    # Not a member of project one -> 403.
    c2.headers["x-project-id"] = str(p1)
    assert c2.get("/runs").status_code == 403


def test_rule_author_cannot_self_approve_and_audit_trail(db):
    project = _project(db, "governed")
    approver1 = _user(db, "approver1@example.com")
    approver2 = _user(db, "approver2@example.com")
    author = _user(db, "author@example.com")
    _member(db, project, approver1, "approver")
    _member(db, project, approver2, "approver")

    c1 = _login("approver1@example.com")
    add = c1.post(
        f"/projects/{project}/members",
        json={"user_id": str(author), "role": "author"},
    )
    assert add.status_code == 201

    rule = {
        "id": "checkout-fare",
        "kind": "QUANTITY_UNIT_FARE",
        "unit_fare": "120.00",
        "options": ["1", "2", "3", "4"],
        "precision": 2,
    }
    submitted = c1.post(f"/projects/{project}/rules", json={"rule": rule})
    assert submitted.status_code == 201
    approval_id = submitted.json()["id"]
    self_approve = c1.post(f"/projects/{project}/rules/{approval_id}/approve")
    assert self_approve.status_code == 403
    assert "cannot approve their own rule" in self_approve.text

    c2 = _login("approver2@example.com")
    approved = c2.post(f"/projects/{project}/rules/{approval_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert c2.post(f"/projects/{project}/rules/{approval_id}/approve").status_code == 409

    # Revoked member loses access; deletion is audited.
    author_client = _login("author@example.com")
    assert author_client.get(f"/projects/{project}/rules").status_code == 200
    run_id = _run(db, project, "to-delete")
    db.commit()
    deleted = author_client.delete(f"/runs/{run_id}")
    assert deleted.status_code == 200
    assert author_client.get(f"/runs/{run_id}").status_code == 404

    revoked = c1.delete(f"/projects/{project}/members/{author}")
    assert revoked.status_code == 200
    assert author_client.get(f"/projects/{project}/rules").status_code == 403

    audit = c2.get(f"/projects/{project}/audit").json()
    actions = [event["action"] for event in audit]
    assert "member.added" in actions
    assert "rule.submitted" in actions
    assert "rule.approved" in actions
    assert "run.deleted" in actions
    assert "member.revoked" in actions
