def test_withheld_artifact_is_never_served(auth_client, withheld_artifact):
    r = auth_client.get(f"/artifacts/{withheld_artifact.id}/url")
    assert r.status_code == 410


def test_signed_url_expires(auth_client, clean_artifact):
    body = auth_client.get(f"/artifacts/{clean_artifact.id}/url").json()
    assert body["expires_at"]
    assert "X-Amz-Signature" in body["url"] or "Signature" in body["url"]
