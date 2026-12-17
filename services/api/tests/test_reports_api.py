from finalizer import finalize_run


def _completed_run_with_report(db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'default') returning id"
    )
    run_id = db.scalar(
        """insert into runs
           (id, project_id, target_url, objective, state, policy_snapshot, finished_at)
           values (gen_random_uuid(), :p, 'http://demo-booking', 'test', 'COMPLETED',
                   '{}'::jsonb, now())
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

    markdown = auth_client.get(f"/runs/{run_id}/report.md")
    assert markdown.status_code == 200
    assert "text/markdown" in markdown.headers["content-type"]
    assert f"Finding {finding_id}" in markdown.text
    assert "Verification: CONFIRMED" in markdown.text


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
