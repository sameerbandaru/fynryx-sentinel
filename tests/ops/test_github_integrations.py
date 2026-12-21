import json

import gh_publish
import pr_intelligence
import pytest
from gate_report import evaluate_gate
from sentinel_runtime.integrations import github


def test_gh_pr_info_and_changed_files_use_authenticated_cli(monkeypatch):
    calls = []

    def fake_run(args, *, input_text=None, timeout=60):
        calls.append((args, input_text, timeout))
        if args[:2] == ["pr", "view"]:
            return json.dumps(
                {
                    "number": 7,
                    "url": "https://github.com/acme/app/pull/7",
                    "title": "Checkout fix",
                    "headRefOid": "abc123",
                    "baseRefOid": "def456",
                    "headRefName": "fix",
                    "baseRefName": "main",
                }
            )
        return "apps/web/checkout.tsx\nREADME.md\n"

    monkeypatch.setattr(github, "run_gh", fake_run)
    info = github.gh_pr_info("https://github.com/acme/app/pull/7")
    assert info["repository"] == "acme/app"
    assert info["number"] == 7
    assert calls[0][0][:3] == ["pr", "view", "https://github.com/acme/app/pull/7"]
    files = github.gh_pr_changed_files("7", "acme/app")
    assert files == ["README.md", "apps/web/checkout.tsx"]
    assert "--repo" in calls[1][0]


def test_gh_upsert_pr_comment_is_idempotent_by_marker(monkeypatch):
    marker = "<!-- sentinel:test -->"
    calls = []

    def fake_run(args, *, input_text=None, timeout=60):
        calls.append((args, input_text))
        if "--paginate" in args:
            return json.dumps(
                [[{"id": 10, "body": "human"}, {"id": 11, "body": marker + " old"}]]
            )
        if args[:2] == ["api", "-X"] and args[2] == "PATCH":
            return json.dumps({"id": 11, "html_url": "https://github.com/c/11"})
        return json.dumps({"id": 12, "html_url": "https://github.com/c/12"})

    monkeypatch.setattr(github, "run_gh", fake_run)
    updated = github.gh_upsert_pr_comment(
        "acme/app", 7, marker + "\nnew body", marker
    )
    assert updated["action"] == "updated"
    patch = calls[1]
    assert patch[0][:4] == ["api", "-X", "PATCH", "repos/acme/app/issues/comments/11"]
    assert json.loads(patch[1]) == {"body": marker + "\nnew body"}

    calls.clear()

    def no_existing(args, *, input_text=None, timeout=60):
        calls.append((args, input_text))
        if "--paginate" in args:
            return json.dumps([[{"id": 10, "body": "human"}]])
        return json.dumps({"id": 12, "html_url": "https://github.com/c/12"})

    monkeypatch.setattr(github, "run_gh", no_existing)
    created = github.gh_upsert_pr_comment("acme/app", 7, marker + "\nbody", marker)
    assert created["action"] == "created"
    assert calls[1][0][:4] == ["api", "-X", "POST", "repos/acme/app/issues/7/comments"]
    with pytest.raises(github.GhError, match="marker"):
        github.gh_upsert_pr_comment("acme/app", 7, "no marker", marker)


def test_check_run_payload_normalizes_annotations(monkeypatch):
    captured = {}

    def fake_run(args, *, input_text=None, timeout=60):
        captured["args"] = args
        captured["payload"] = json.loads(input_text)
        return json.dumps({"id": 99, "html_url": "https://github.com/check/99"})

    monkeypatch.setattr(github, "run_gh", fake_run)
    result = github.gh_publish_check_run(
        "acme/app",
        "abc123",
        name="Sentinel Release Gate",
        conclusion="failure",
        title="Blocked",
        summary="summary",
        annotations=[
            {
                "path": "apps/web/checkout.tsx",
                "start_line": 12,
                "end_line": 12,
                "annotation_level": "failure",
                "message": "Total wrong",
            },
            {
                "path": "../outside.txt",
                "start_line": 1,
                "end_line": 1,
                "annotation_level": "failure",
                "message": "must be skipped",
            },
            {
                "path": "/absolute.txt",
                "start_line": 1,
                "end_line": 1,
                "annotation_level": "failure",
                "message": "must be skipped",
            },
            {
                "path": "README.md",
                "start_line": 0,
                "end_line": 0,
                "annotation_level": "bogus",
                "message": "bad line must be skipped",
            },
        ],
    )
    assert result["id"] == 99
    assert result["annotations"] == 1
    payload = captured["payload"]
    assert payload["conclusion"] == "failure"
    assert payload["head_sha"] == "abc123"
    assert payload["output"]["annotations"] == [
        {
            "path": "apps/web/checkout.tsx",
            "start_line": 12,
            "end_line": 12,
            "annotation_level": "failure",
            "message": "Total wrong",
        }
    ]
    with pytest.raises(github.GhError, match="conclusion"):
        github.gh_publish_check_run(
            "acme/app",
            "abc123",
            name="x",
            conclusion="not-real",
            title="x",
            summary="x",
        )


def test_commit_status_payload_and_validation(monkeypatch):
    captured = {}

    def fake_run(args, *, input_text=None, timeout=60):
        captured["payload"] = json.loads(input_text)
        return json.dumps({"id": 5, "url": "https://github.com/status/5"})

    monkeypatch.setattr(github, "run_gh", fake_run)
    result = github.gh_publish_commit_status(
        "acme/app",
        "abc123",
        state="failure",
        context="sentinel/release-gate",
        description="x" * 200,
    )
    assert result["state"] == "failure"
    assert len(captured["payload"]["description"]) <= 140
    with pytest.raises(github.GhError, match="invalid commit status"):
        github.gh_publish_commit_status(
            "acme/app", "abc123", state="unknown", context="c", description="d"
        )


def _pr_result():
    return {
        "changed_files": [
            "apps/web/checkout.tsx",
            "README.md",
        ],
        "selected": [
            {
                "id": "checkout",
                "name": "Checkout fare",
                "matched_files": ["apps/web/checkout.tsx"],
                "reason": "changed file matched reviewed journey pattern",
            }
        ],
        "skipped": [
            {
                "id": "landing",
                "name": "Landing sign-in",
                "reason": "no changed file matched reviewed journey pattern",
            }
        ],
        "unmapped_changed_files": ["README.md"],
        "coverage": {"selected": 1, "total": 2, "ratio": 0.5},
        "cost_units": 0,
        "model_calls": 0,
        "elapsed_ms": 0.4,
        "read_only": True,
    }


def test_pr_comment_rendering_and_publish(monkeypatch):
    result = _pr_result()
    body = pr_intelligence.render_pr_comment(result)
    assert pr_intelligence.COMMENT_MARKER in body
    assert "Checkout fare" in body
    assert "Landing sign-in" in body
    assert "README.md" in body
    assert "50%" in body
    assert "0 model calls" in body

    calls = []
    monkeypatch.setattr(
        pr_intelligence,
        "gh_upsert_pr_comment",
        lambda repo, number, body, marker: calls.append(
            ("comment", repo, number, marker)
        )
        or {"action": "created", "id": 1, "url": "u"}
    )
    monkeypatch.setattr(
        pr_intelligence,
        "gh_publish_commit_status",
        lambda repo, sha, **kwargs: calls.append(("status", repo, sha, kwargs))
        or {"id": 2, "url": "s", "state": kwargs["state"]},
    )
    pr = {
        "number": 7,
        "url": "https://github.com/acme/app/pull/7",
        "headRefOid": "abc123",
        "repository": "acme/app",
    }
    writes = pr_intelligence.publish_pr_intelligence(
        result, pr, post_comment=True, status="success"
    )
    assert [item["kind"] for item in writes] == ["pr_comment", "commit_status"]
    assert calls[0][0] == "comment"
    assert calls[1][0] == "status"
    assert calls[1][3]["state"] == "success"


def _report(**overrides):
    report = {
        "run_id": "r1",
        "state": "COMPLETED",
        "partial": False,
        "termination_reason": None,
        "target_url": "http://demo-booking/checkout",
        "executions": [
            {"role": "EXPLORER", "state": "COMPLETED"},
            {"role": "FUNCTIONAL", "state": "COMPLETED"},
        ],
        "findings": [],
    }
    report.update(overrides)
    return report


def test_gate_publication_decisions_and_annotations():
    clean = _report()
    result = evaluate_gate(clean)
    publication = gh_publish.build_gate_publication(result, clean)
    assert result["exit_code"] == 0
    assert publication["decision"] == "PASS"
    assert publication["conclusion"] == "success"
    assert publication["annotations"] == []
    assert "Sentinel release gate: PASS" in publication["comment_body"]

    blocked = _report(
        findings=[
            {
                "id": "f1",
                "title": "Total wrong",
                "severity": "high",
                "verification_status": "CONFIRMED",
                "evidence_completeness": "COMPLETE",
                "release_eligible": True,
                "expectation_status": "VALIDATED",
                "expected": "480.00",
                "actual": "120.00",
                "path": "apps/web/checkout.tsx",
                "line": 42,
            }
        ]
    )
    result = evaluate_gate(blocked)
    publication = gh_publish.build_gate_publication(result, blocked)
    assert result["exit_code"] == 1
    assert publication["decision"] == "BLOCK"
    assert publication["conclusion"] == "failure"
    assert publication["annotations"][0]["path"] == "apps/web/checkout.tsx"
    assert publication["annotations"][0]["start_line"] == 42
    assert "Total wrong" in publication["comment_body"]

    unsafe = json.loads(json.dumps(blocked))
    unsafe["findings"][0]["path"] = "../outside.txt"
    publication = gh_publish.build_gate_publication(evaluate_gate(unsafe), unsafe)
    assert publication["annotations"] == []

    untrusted = _report(state="CANCELLED", partial=True)
    result = evaluate_gate(untrusted)
    publication = gh_publish.build_gate_publication(result, untrusted)
    assert result["exit_code"] == 2
    assert publication["decision"] == "NO_TRUSTWORTHY_DECISION"
    assert publication["conclusion"] == "failure"
    assert "No-trustworthy-decision problems" in publication["comment_body"]


def test_publish_gate_calls_selected_github_targets(monkeypatch):
    calls = []
    monkeypatch.setattr(
        gh_publish,
        "gh_upsert_pr_comment",
        lambda repo, number, body, marker: calls.append(("comment", repo, number, marker))
        or {"action": "created", "id": 1, "url": "c"},
    )
    monkeypatch.setattr(
        gh_publish,
        "gh_publish_check_run",
        lambda repo, sha, **kwargs: calls.append(("check", repo, sha, kwargs))
        or {"id": 2, "url": "chk", "conclusion": kwargs["conclusion"], "annotations": 0},
    )
    monkeypatch.setattr(
        gh_publish,
        "gh_publish_commit_status",
        lambda repo, sha, **kwargs: calls.append(("status", repo, sha, kwargs))
        or {"id": 3, "url": "st", "state": kwargs["state"]},
    )
    report = _report()
    result = evaluate_gate(report)
    pr = {
        "number": 7,
        "url": "https://github.com/acme/app/pull/7",
        "headRefOid": "abc123",
        "repository": "acme/app",
    }
    writes = gh_publish.publish_gate(
        result, report, pr, comment=True, check_run=True, commit_status=True
    )
    assert [item["kind"] for item in writes] == [
        "pr_comment",
        "check_run",
        "commit_status",
    ]
    assert [call[0] for call in calls] == ["comment", "check", "status"]
    assert calls[1][3]["conclusion"] == "success"
    assert calls[2][3]["state"] == "success"
