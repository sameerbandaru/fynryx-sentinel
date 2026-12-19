from urllib.parse import urlsplit

import routes.artifacts as artifacts_route
from artifacts.signing import signed_url


class _Store:
    def get(self, key):
        return b"evidence-bytes"


def _content_path(artifact_id, key, minutes=5):
    url, _ = signed_url(str(artifact_id), key, minutes=minutes)
    parsed = urlsplit(url)
    return f"{parsed.path}?{parsed.query}"


def test_signed_content_is_served(auth_client, clean_artifact, monkeypatch):
    monkeypatch.setattr(artifacts_route, "MinioArtifactStore", lambda: _Store())
    response = auth_client.get(_content_path(clean_artifact.id, "runs/clean.png"))
    assert response.status_code == 200
    assert response.content == b"evidence-bytes"


def test_tampered_signature_is_rejected(auth_client, clean_artifact, monkeypatch):
    monkeypatch.setattr(artifacts_route, "MinioArtifactStore", lambda: _Store())
    path = _content_path(clean_artifact.id, "runs/clean.png")
    response = auth_client.get(path.replace("Signature=", "Signature=bad"))
    assert response.status_code == 403


def test_expired_signature_is_rejected(auth_client, clean_artifact):
    response = auth_client.get(
        _content_path(clean_artifact.id, "runs/clean.png", minutes=-1)
    )
    assert response.status_code == 403


def test_withheld_artifact_content_is_never_served(
    auth_client, withheld_artifact, monkeypatch
):
    monkeypatch.setattr(artifacts_route, "MinioArtifactStore", lambda: _Store())
    response = auth_client.get(
        _content_path(withheld_artifact.id, "runs/withheld.png")
    )
    assert response.status_code == 410


class _MissingStore:
    def get(self, key):
        raise RuntimeError("object missing")


def test_unavailable_artifact_content_returns_404(auth_client, clean_artifact, monkeypatch):
    monkeypatch.setattr(artifacts_route, "MinioArtifactStore", lambda: _MissingStore())
    response = auth_client.get(_content_path(clean_artifact.id, "runs/clean.png"))
    assert response.status_code == 404


def test_unknown_artifact_content_returns_404(auth_client):
    response = auth_client.get(
        "/artifacts/00000000-0000-0000-0000-000000000000/content"
        "?expires=9999999999&Signature=abc"
    )
    assert response.status_code == 404
