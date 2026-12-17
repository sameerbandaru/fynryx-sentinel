def test_finding_response_separates_statuses(auth_client, confirmed_finding):
    f = auth_client.get(f"/findings/{confirmed_finding.id}").json()
    assert f["verification_status"] == "CONFIRMED"
    assert f["evidence_completeness"] == "COMPLETE"
    assert f["release_eligible"] is True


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
    assert [(a["attempt_no"], a["outcome"]) for a in f["verification_attempts"]] == [
        (1, "REPRODUCED"),
        (2, "REPRODUCED"),
    ]
