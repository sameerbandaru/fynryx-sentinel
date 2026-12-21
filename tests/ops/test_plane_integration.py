import json

import pytest
from sentinel_runtime.integrations import plane
from sentinel_runtime.integrations.plane import (
    PlaneClient,
    PlaneConfig,
    PlaneError,
    collect_comparison_work_items,
    collect_report_work_items,
    is_validated_blocker,
    plane_config_status,
    sync_work_items,
)


class FakePlane:
    def __init__(self, existing=None, states=None):
        self.items = [dict(item) for item in (existing or [])]
        self.states = states or [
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
        return next(state["id"] for state in states if state["group"] == "unstarted")

    def done_state_id(self, states):
        return next(state["id"] for state in states if state["group"] == "completed")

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


def _blocker(**overrides):
    finding = {
        "id": "finding-1",
        "title": "Total wrong",
        "severity": "high",
        "verification_status": "CONFIRMED",
        "evidence_completeness": "COMPLETE",
        "release_eligible": True,
        "expectation_status": "VALIDATED",
        "expected": "total is 480.00",
        "actual": "total is 120.00",
        "routes": ["/checkout"],
        "elements": ["#total"],
        "assertion": {"kind": "NUMERIC_EQUALS", "expected": "480.00"},
        "expectation_source": {"source": "reviewed-rule"},
    }
    finding.update(overrides)
    return finding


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


def _comparison(**overrides):
    cases = []
    for quantity, expected in (("1", "120.00"), ("2", "240.00")):
        cases.append(
            {
                "case_id": f"checkout-fare:q={quantity}",
                "quantity": quantity,
                "expected": expected,
                "test_sha256": "a" * 64,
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
    payload = {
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
    }
    payload.update(overrides)
    return payload


def test_validated_blocker_contract_excludes_model_guesses():
    assert is_validated_blocker(_blocker()) is True
    for field, value in (
        ("release_eligible", False),
        ("verification_status", "UNVERIFIED"),
        ("evidence_completeness", "INCOMPLETE"),
        ("expectation_status", "UNREVIEWED"),
    ):
        assert is_validated_blocker(_blocker(**{field: value})) is False
    report = {
        "run_id": "run-1",
        "target_url": "http://demo-booking",
        "findings": [
            _blocker(),
            _blocker(id="finding-2", expectation_status="UNREVIEWED"),
        ],
    }
    items = collect_report_work_items(report)
    assert [item["external_id"] for item in items] == ["finding:finding-1"]
    item = items[0]
    assert item["external_source"] == "sentinel"
    assert item["priority"] == "high"
    assert item["name"].startswith("[Sentinel] high:")
    assert "finding-1" in item["description_html"]
    assert "reviewed-rule" in item["description_html"]
    assert item["metadata"] == {"finding_id": "finding-1", "run_id": "run-1"}


def test_plane_payload_escapes_untrusted_text():
    item = collect_report_work_items(
        {
            "run_id": "r1",
            "target_url": "http://demo-booking",
            "findings": [
                _blocker(
                    title="<script>alert(1)</script>",
                    expected="<img src=x onerror=1>",
                )
            ],
        }
    )[0]
    assert "<script>" not in item["name"]
    assert "<img" not in item["description_html"]
    assert "&lt;img src=x onerror=1&gt;" in item["description_html"]


def test_sync_creates_then_updates_by_external_id_without_duplicates():
    fake = FakePlane()
    items = collect_report_work_items(
        {
            "run_id": "r1",
            "target_url": "http://demo-booking",
            "findings": [_blocker()],
        }
    )
    first = sync_work_items(fake, items)
    assert first["created"] == 1 and first["updated"] == 0
    assert len(fake.created) == 1
    assert fake.created[0]["external_source"] == "sentinel"
    assert fake.created[0]["external_id"] == "finding:finding-1"
    assert fake.created[0]["state"] == "todo-state"
    assert first["items"][0]["work_item_id"] == "wi-1"

    second = sync_work_items(fake, items)
    assert second["created"] == 0 and second["updated"] == 1
    assert len(fake.items) == 1
    assert len(fake.created) == 1
    assert len(fake.updated) == 1
    assert "state" not in fake.updated[0][1]
    assert fake.updated[0][0] == "wi-1"


def test_sync_dry_run_plans_without_writing_and_reopen_sets_state():
    fake = FakePlane()
    items = collect_report_work_items(
        {
            "run_id": "r1",
            "target_url": "http://demo-booking",
            "findings": [_blocker()],
        }
    )
    planned = sync_work_items(fake, items, dry_run=True)
    assert planned["created"] == 1
    assert fake.items == []
    assert fake.created == []

    sync_work_items(fake, items)
    fake.items[0]["state"] = "done-state"
    reopened = sync_work_items(fake, items, reopen=True)
    assert reopened["updated"] == 1
    assert fake.updated[-1][1]["state"] == "todo-state"


def test_sync_empty_items_is_a_noop_without_api_calls():
    class Exploding:
        def list_work_items(self):
            raise AssertionError("no API call expected")

    assert sync_work_items(Exploding(), []) == {
        "dry_run": False,
        "created": 0,
        "updated": 0,
        "items": [],
    }


def test_comparison_sync_only_accepts_trustworthy_blockers():
    payload = _comparison()
    assert collect_comparison_work_items(payload) == []

    def partial(cases):
        cases[1]["attempts"]["candidate"] = [
            _attempt("assertion_failed", "120.00", "240.00"),
            _attempt("assertion_failed", "120.00", "240.00"),
        ]

    payload = _comparison()
    partial(payload["cases"])
    items = collect_comparison_work_items(payload, comparison_id="cmp-1")
    assert len(items) == 1
    item = items[0]
    assert item["external_id"] == "comparison:cmp-1:checkout-fare:q=2"
    assert item["priority"] == "high"
    assert "240.00" in item["description_html"]
    assert "120.00" in item["description_html"]
    assert "a" * 64 in item["description_html"]
    assert "evidence-2" in item["description_html"]
    assert item["metadata"]["case_id"] == "checkout-fare:q=2"
    assert item["metadata"]["rule_id"] == "checkout-fare"

    broken = _comparison()
    broken["cases"][0]["attempts"]["candidate"] = [
        {"status": "execution_error"},
        {"status": "execution_error"},
    ]
    with pytest.raises(PlaneError, match="refusing to sync an untrustworthy comparison"):
        collect_comparison_work_items(broken)


def test_plane_config_validation_and_public_status_never_leak_key():
    env = {
        "PLANE_BASE_URL": "https://jira.example/",
        "PLANE_WORKSPACE_SLUG": "fynryx",
        "PLANE_API_KEY": "plane_api_secret",
        "PLANE_PROJECT_ID": "project-123",
    }
    config = PlaneConfig.from_env(environ=env)
    assert config.base_url == "https://jira.example"
    assert config.workspace_slug == "fynryx"
    public = config.public_dict()
    assert "api_key" not in public
    assert "plane_api_secret" not in json.dumps(public)

    status = plane_config_status(environ=env)
    assert status["configured"] is True
    assert "plane_api_secret" not in json.dumps(status)

    with pytest.raises(PlaneError, match="missing"):
        PlaneConfig.from_env(environ={})
    bad = dict(env, PLANE_WORKSPACE_SLUG="../admin")
    with pytest.raises(PlaneError, match="invalid characters"):
        PlaneConfig.from_env(environ=bad)


def test_plane_client_encodes_url_and_sends_api_key(monkeypatch):
    seen = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"results": []}'

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["method"] = request.get_method()
        seen["headers"] = {k.lower(): v for k, v in request.header_items()}
        seen["timeout"] = timeout
        return Response()

    monkeypatch.setattr(plane.urllib.request, "urlopen", fake_urlopen)
    config = PlaneConfig(
        base_url="https://plane.example",
        workspace_slug="fynryx",
        api_key="secret-key",
        project_id="project-123",
    )
    client = PlaneClient(config)
    assert client.list_states() == []
    assert seen["url"].endswith(
        "/api/v1/workspaces/fynryx/projects/project-123/states/"
    )
    assert seen["method"] == "GET"
    assert seen["headers"]["x-api-key"] == "secret-key"
    assert seen["headers"]["content-type"] == "application/json"
    assert seen["timeout"] == 15.0
