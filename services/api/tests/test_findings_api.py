def test_finding_response_separates_statuses(auth_client, confirmed_finding):
    f = auth_client.get(f"/findings/{confirmed_finding.id}").json()
    assert f["verification_status"] == "CONFIRMED"
    assert f["evidence_completeness"] == "COMPLETE"
    assert f["release_eligible"] is True
    assert "assertion" in f


def test_findings_list_can_filter_by_verification_status(auth_client, db, confirmed_finding):
    run_id = confirmed_finding.run_id if hasattr(confirmed_finding, "run_id") else None
    if run_id is None:
        run_id = db.scalar(
            "select run_id from findings where id=:id", {"id": confirmed_finding.id}
        )
    db.execute(
        """insert into findings
           (id, run_id, fingerprint, category, title, severity, confidence,
            verification_status, evidence_completeness, release_eligible,
            expected, actual, routes, elements, failure_signature)
           values (gen_random_uuid(), :r, 'fp2', 'FUNCTIONAL', 'Other wrong',
                   'low', 0.2, 'UNVERIFIED', 'INCOMPLETE', false,
                   'x', 'y', '[]'::jsonb, '[]'::jsonb, 'sig2')""",
        {"r": run_id},
    )
    db.commit()
    all_findings = auth_client.get(f"/runs/{run_id}/findings").json()
    assert {item["verification_status"] for item in all_findings} == {"CONFIRMED", "UNVERIFIED"}
    confirmed = auth_client.get(
        f"/runs/{run_id}/findings", params={"verification_status": "CONFIRMED"}
    ).json()
    assert [item["title"] for item in confirmed] == ["Total wrong"]
    assert (
        auth_client.get(
            f"/runs/{run_id}/findings", params={"verification_status": "BOGUS"}
        ).status_code
        == 422
    )


def test_finding_detail_includes_evidence_and_attempts(auth_client, db, confirmed_finding):
    artifact_id = db.scalar(
        """insert into artifacts
           (id, run_id, kind, content_type, storage_key, sha256, size,
            redaction_status, policy_version)
           select gen_random_uuid(), run_id, 'screenshot', 'image/png',
                  'runs/shot.png', 'abc', 1, 'CLEAN', 'v1'
           from findings where id=:f
           returning id""",
        {"f": confirmed_finding.id},
    )
    db.execute(
        """insert into finding_evidence (finding_id, artifact_id, role)
           values (cast(:f as uuid), cast(:a as uuid), 'screenshot')""",
        {"f": str(confirmed_finding.id), "a": str(artifact_id)},
    )
    db.execute(
        """insert into verification_attempts
           (id, finding_id, attempt_no, outcome, assertion_results, finished_at)
           values (gen_random_uuid(), cast(:f as uuid), 1, 'REPRODUCED', '{}'::jsonb, now()),
                  (gen_random_uuid(), cast(:f as uuid), 2, 'REPRODUCED', '{}'::jsonb, now())""",
        {"f": str(confirmed_finding.id)},
    )
    db.commit()

    f = auth_client.get(f"/findings/{confirmed_finding.id}").json()
    assert [item["role"] for item in f["evidence"]] == ["screenshot"]
    assert f["evidence"][0]["artifact_id"] == str(artifact_id)
    assert f["evidence"][0]["redaction_status"] == "CLEAN"
    assert f["evidence"][0]["sha256"] == "abc"
    assert f["evidence"][0]["size"] == 1
    assert f["evidence"][0]["policy_version"] == "v1"
    assert [(a["attempt_no"], a["outcome"]) for a in f["verification_attempts"]] == [
        (1, "REPRODUCED"),
        (2, "REPRODUCED"),
    ]
