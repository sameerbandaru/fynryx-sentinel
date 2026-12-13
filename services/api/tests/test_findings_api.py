def test_finding_response_separates_statuses(auth_client, confirmed_finding):
    f = auth_client.get(f"/findings/{confirmed_finding.id}").json()
    assert f["verification_status"] == "CONFIRMED"
    assert f["evidence_completeness"] == "COMPLETE"
    assert f["release_eligible"] is True
