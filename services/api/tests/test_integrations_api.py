import json

from auth.passwords import hash_password
from fastapi.testclient import TestClient
from main import app

from services import plane_integration


class FakePlane:
    def __init__(self):
        self.items = []
        self.states = [
            {"id": "todo-state", "name": "Todo", "group": "unstarted"},
            {"id": "done-state", "name": "Done", "group": "completed"},
        ]
        self.created = []
        self.updated = []

    def list_work_items(self):
        return [dict(item) for item in self.items]

    def list_states(self):
        return list(self.states)

    def open_state_id(self, states):
        return "todo-state"

    def done_state_id(self, states):
        return "done-state"

    def create_work_item(self, payload):
        item = {"id": f"wi-{len(self.items) + 1}", **payload}
        self.items.append(item)
        self.created.append(payload)
        return item

    def update_work_item(self, work_item_id, payload):
        self.updated.append((work_item_id, payload))
        for item in self.items:
            if item["id"] == work_item_id:
                item.update(payload)
                return item
        raise AssertionError("unknown work item")

    def work_item_url(self, work_item_id):
        return f"https://plane.test/fynryx/projects/p/issues/{work_item_id}"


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


def _finding(db, run_id, fingerprint, *, validated=True, title="Total wrong"):
    return db.scalar(
        """insert into findings
           (id, run_id, fingerprint, category, title, severity, confidence,
            verification_status, evidence_completeness, release_eligible,
            expected, actual, routes, elements, failure_signature,
            expectation_status, expectation_source, assertion)
           values (gen_random_uuid(), :r, :fp, 'FUNCTIONAL', :title, 'high',
                   0.9, :vs, :ec, :re, 'total is 480.00', 'total is 120.00',
                   '["/checkout"]'::jsonb, '["#total"]'::jsonb, 'sig',
                   :es, '{"source":"reviewed"}'::jsonb,
                   '{"kind":"NUMERIC_EQUALS"}'::jsonb)
           returning id""",
        {
            "r": run_id,
            "fp": fingerprint,
            "title": title,
            "vs": "CONFIRMED" if validated else "UNVERIFIED",
            "ec": "COMPLETE" if validated else "INCOMPLETE",
            "re": validated,
            "es": "VALIDATED" if validated else "UNREVIEWED",
        },
    )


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


def _comparison_payload():
    cases = []
    for quantity, expected in (("1", "120.00"), ("2", "240.00")):
        cases.append(
            {
                "case_id": f"checkout-fare:q={quantity}",
                "quantity": quantity,
                "expected": expected,
                "test_sha256": "b" * 64,
                "evidence_ids": [f"evidence-{quantity}"],
                "attempts": {
                    "candidate": [
                        _attempt("passed", expected, expected),
                        _attempt("passed", expected, expected),
                    ],
                    "reference": [
                        _attempt("passed", expected, expected),
                        _attempt("passed", expected, expected),
                    ],
                },
            }
        )
    cases[1]["attempts"]["candidate"] = [
        _attempt("assertion_failed", "120.00", "240.00"),
        _attempt("assertion_failed", "120.00", "240.00"),
    ]
    return {
        "version": 1,
        "rule": {
            "id": "checkout-fare",
            "kind": "QUANTITY_UNIT_FARE",
            "unit_fare": "120.00",
            "options": ["1", "2"],
            "max_cases": 2,
        },
        "candidate_build": {"id": "candidate-build", "target_url": "http://demo-booking"},
        "reference_build": {"id": "reference-build", "target_url": "http://demo-booking"},
        "environment": {"browser": "chromium"},
        "required_case_ids": ["checkout-fare:q=1", "checkout-fare:q=2"],
        "cases": cases,
        "decision": "BLOCK",
    }


def test_plane_sync_is_scoped_audited_idempotent_and_resolves(db, monkeypatch):
    project = _project(db, "plane-project")
    author = _user(db, "author@example.com")
    viewer = _user(db, "viewer@example.com")
    _member(db, project, author, "author")
    _member(db, project, viewer, "viewer")
    run_id = _run(db, project)
    finding_id = _finding(db, run_id, "fp-valid")
    _finding(db, run_id, "fp-unverified", validated=False, title="Model guess")
    db.commit()

    fake = FakePlane()
    monkeypatch.setattr(plane_integration, "_client", lambda client=None: fake)
    client = _login("author@example.com")
    client.headers["x-project-id"] = str(project)

    first = client.post(f"/runs/{run_id}/integrations/plane/sync", json={})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["created"] == 1 and body["updated"] == 0
    assert len(fake.items) == 1
    assert fake.items[0]["external_id"] == f"finding:{finding_id}"
    assert "Model guess" not in json.dumps(fake.items)

    second = client.post(f"/runs/{run_id}/integrations/plane/sync")
    assert second.status_code == 200, second.text
    assert second.json()["created"] == 0 and second.json()["updated"] == 1
    assert len(fake.items) == 1
    assert len(fake.created) == 1

    links = client.get(f"/projects/{project}/integrations/plane/links")
    assert links.status_code == 200, links.text
    assert len(links.json()) == 1
    link = links.json()[0]
    assert link["internal_type"] == "finding"
    assert link["internal_id"] == str(finding_id)
    assert link["external_id"] == "wi-1"

    audit = client.get(f"/projects/{project}/audit").json()
    assert "plane.sync.completed" in [event["action"] for event in audit]

    resolved = client.post(f"/findings/{finding_id}/integrations/plane/resolve")
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["resolved"] == 1
    assert fake.updated[-1][1] == {"state": "done-state"}
    audit = client.get(f"/projects/{project}/audit").json()
    assert "plane.finding.resolved" in [event["action"] for event in audit]

    viewer_client = _login("viewer@example.com")
    viewer_client.headers["x-project-id"] = str(project)
    assert viewer_client.get(f"/projects/{project}/integrations/plane/links").status_code == 200
    assert viewer_client.post(f"/runs/{run_id}/integrations/plane/sync").status_code == 403
    assert viewer_client.post(f"/findings/{finding_id}/integrations/plane/resolve").status_code == 403


def test_plane_sync_no_blockers_is_noop_and_missing_config_is_503(db, monkeypatch):
    project = _project(db, "noop-project")
    author = _user(db, "author2@example.com")
    _member(db, project, author, "author")
    run_id = _run(db, project)
    _finding(db, run_id, "fp-only-guess", validated=False)
    db.commit()

    def explode(client=None):
        raise AssertionError("no Plane client should be created for zero blockers")

    monkeypatch.setattr(plane_integration, "_client", explode)
    client = _login("author2@example.com")
    client.headers["x-project-id"] = str(project)
    noop = client.post(f"/runs/{run_id}/integrations/plane/sync")
    assert noop.status_code == 200, noop.text
    assert noop.json()["created"] == 0 and noop.json()["items"] == []

    _finding(db, run_id, "fp-real")
    db.commit()
    monkeypatch.undo()
    for name in (
        "PLANE_BASE_URL",
        "PLANE_WORKSPACE_SLUG",
        "PLANE_API_KEY",
        "PLANE_PROJECT_ID",
    ):
        monkeypatch.delenv(name, raising=False)
    missing = client.post(f"/runs/{run_id}/integrations/plane/sync")
    assert missing.status_code == 503
    assert "missing" in missing.text


def test_plane_comparison_sync_and_cross_project_denial(db, monkeypatch):
    project = _project(db, "compare-project")
    other = _project(db, "other-project")
    author = _user(db, "author3@example.com")
    outsider = _user(db, "outsider@example.com")
    _member(db, project, author, "author")
    _member(db, other, outsider, "admin")
    run_id = _run(db, project)
    comparison_id = db.scalar(
        """insert into comparisons (id, run_id, version, decision, payload)
           values (gen_random_uuid(), :r, 1, 'BLOCK', cast(:p as jsonb))
           returning id""",
        {"r": run_id, "p": json.dumps(_comparison_payload())},
    )
    db.commit()

    fake = FakePlane()
    monkeypatch.setattr(plane_integration, "_client", lambda client=None: fake)
    client = _login("author3@example.com")
    client.headers["x-project-id"] = str(project)
    synced = client.post(
        f"/runs/{run_id}/integrations/plane/sync",
        json={"comparison_id": str(comparison_id)},
    )
    assert synced.status_code == 200, synced.text
    assert synced.json()["created"] == 1
    assert fake.items[0]["external_id"] == (
        f"comparison:{comparison_id}:checkout-fare:q=2"
    )
    links = client.get(f"/projects/{project}/integrations/plane/links").json()
    assert links[0]["internal_type"] == "comparison_case"
    assert links[0]["metadata"]["case_id"] == "checkout-fare:q=2"

    outsider_client = _login("outsider@example.com")
    outsider_client.headers["x-project-id"] = str(other)
    denied = outsider_client.post(f"/runs/{run_id}/integrations/plane/sync")
    assert denied.status_code == 403


def test_settings_reports_plane_configuration_without_secret(client, monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "https://jira.example")
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "fynryx")
    monkeypatch.setenv("PLANE_PROJECT_ID", "project-123")
    monkeypatch.setenv("PLANE_API_KEY", "plane_api_super_secret")
    response = client.get("/settings")
    assert response.status_code == 401
    client.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    response = client.get("/settings")
    assert response.status_code == 200
    plane = response.json()["integrations"]["plane"]
    assert plane["configured"] is True
    assert plane["api_key_configured"] is True
    assert "super_secret" not in response.text
