from finalizer import finalize_run


def _completed_run_with_report(db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'default') returning id"
    )
    run_id = db.scalar(
        """insert into runs
           (id, project_id, target_url, objective, state, policy_snapshot, finished_at)
           values (gen_random_uuid(), :p, 'http://demo-booking', 'test', 'COMPLETED',
                   '{"mode": "SAFE_TEST"}'::jsonb, now())
           returning id""",
        {"p": project_id},
    )
    finding_id = db.scalar(
        """insert into findings
           (id, run_id, fingerprint, category, title, severity, confidence,
            verification_status, evidence_completeness, release_eligible,
            expected, actual, routes, elements, failure_signature)
           values (gen_random_uuid(), :r, 'fp1', 'FUNCTIONAL', 'Total wrong',
                   'medium', 0.5, 'CONFIRMED', 'COMPLETE', true,
                   'total is 360', 'total is 120', '["/checkout"]'::jsonb,
                   '["#total"]'::jsonb, 'sig')
           returning id""",
        {"r": run_id},
    )
    artifact_id = db.scalar(
        """insert into artifacts
           (id, run_id, kind, content_type, storage_key, sha256, size,
            redaction_status, policy_version)
           values (gen_random_uuid(), :r, 'screenshot', 'image/png',
                   'runs/report-shot.png', 'abc', 1, 'CLEAN', 'v1')
           returning id""",
        {"r": run_id},
    )
    db.execute(
        """insert into finding_evidence (finding_id, artifact_id, role)
           values (cast(:f as uuid), cast(:a as uuid), 'screenshot')""",
        {"f": str(finding_id), "a": str(artifact_id)},
    )
    db.execute(
        """insert into verification_attempts
           (id, finding_id, attempt_no, outcome, assertion_results, finished_at)
           values (gen_random_uuid(), cast(:f as uuid), 1, 'REPRODUCED', '{}'::jsonb, now()),
                  (gen_random_uuid(), cast(:f as uuid), 2, 'REPRODUCED', '{}'::jsonb, now())""",
        {"f": str(finding_id)},
    )
    db.execute(
        """insert into agent_executions (id, run_id, role, state, attempt_id, usage)
           values (gen_random_uuid(), :r, 'EXPLORER', 'COMPLETED', gen_random_uuid(),
                   '{"calls": 2, "input_tokens": 100, "output_tokens": 50,
                     "cost_units": 3}'::jsonb)""",
        {"r": run_id},
    )
    db.commit()
    assert finalize_run(db, run_id) is not None
    db.commit()
    return run_id, finding_id


def test_report_export_returns_snapshot_json_and_markdown(auth_client, db):
    run_id, finding_id = _completed_run_with_report(db)

    response = auth_client.get(f"/runs/{run_id}/report")
    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == str(run_id)
    assert body["state"] == "COMPLETED"
    assert body["partial"] is False
    assert body["findings"][0]["id"] == str(finding_id)
    assert body["findings"][0]["release_eligible"] is True
    assert body["findings"][0]["title"] == "Total wrong"
    assert body["findings"][0]["expected"] == "total is 360"
    assert body["findings"][0]["actual"] == "total is 120"
    assert body["findings"][0]["routes"] == ["/checkout"]
    assert [a["outcome"] for a in body["findings"][0]["verification_attempts"]] == [
        "REPRODUCED",
        "REPRODUCED",
    ]
    assert body["findings"][0]["evidence"][0]["role"] == "screenshot"
    assert body["findings"][0]["evidence"][0]["kind"] == "screenshot"
    assert body["findings"][0]["evidence"][0]["sha256"] == "abc"
    assert body["target_url"] == "http://demo-booking"
    assert body["objective"] == "test"
    assert body["mode"] == "SAFE_TEST"
    assert body["executions"][0]["role"] == "EXPLORER"
    assert body["executions"][0]["usage"]["cost_units"] == 3

    markdown = auth_client.get(f"/runs/{run_id}/report.md")
    assert markdown.status_code == 200
    assert "text/markdown" in markdown.headers["content-type"]
    assert f"Finding {finding_id}" in markdown.text
    assert "Verification: CONFIRMED" in markdown.text
    assert "Total wrong" in markdown.text
    assert "Expected: total is 360" in markdown.text
    assert "Actual: total is 120" in markdown.text
    assert "Routes: /checkout" in markdown.text
    assert "Mode: SAFE_TEST" in markdown.text
    assert "Attempt 1: REPRODUCED" in markdown.text
    assert "screenshot: screenshot (CLEAN) sha256=abc" in markdown.text
    assert "## Agents" in markdown.text
    assert "EXPLORER: COMPLETED" in markdown.text
    assert "2 calls" in markdown.text
    assert "3 units" in markdown.text

    sarif = auth_client.get(f"/runs/{run_id}/report.sarif")
    assert sarif.status_code == 200
    assert "application/sarif+json" in sarif.headers["content-type"]
    document = sarif.json()
    assert document["version"] == "2.1.0"
    assert document["runs"][0]["tool"]["driver"]["name"] == "Fynryx Sentinel"
    result = document["runs"][0]["results"][0]
    assert result["level"] == "error"
    assert result["ruleId"] == "sentinel/functional"
    assert result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "/checkout"
    assert result["properties"]["releaseEligible"] is True
    assert result["properties"]["evidence"][0]["sha256"] == "abc"


def test_report_export_404_before_finalization(auth_client, db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'default') returning id"
    )
    run_id = db.scalar(
        """insert into runs (id, project_id, target_url, objective, state, policy_snapshot)
           values (gen_random_uuid(), :p, 'http://demo-booking', 'test', 'RUNNING',
                   '{}'::jsonb) returning id""",
        {"p": project_id},
    )
    db.commit()
    assert auth_client.get(f"/runs/{run_id}/report").status_code == 404
    assert auth_client.get(f"/runs/{run_id}/report.md").status_code == 404
    assert auth_client.get(f"/runs/{run_id}/report.sarif").status_code == 404
