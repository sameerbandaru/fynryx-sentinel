import json

from security.redaction import redact_for_provider


def test_provider_payload_never_contains_secrets():
    payload = {
        "headers": {"Authorization": "Bearer super-secret", "Cookie": "session=abc"},
        "body": "password=hunter2&token=xyz",
        "dom": '<input type="password" value="hunter2">',
    }
    redacted, status = redact_for_provider(payload)
    encoded = json.dumps(redacted)
    assert "super-secret" not in encoded
    assert "hunter2" not in encoded
    assert "xyz" not in encoded
    assert status == "REDACTED"


def test_private_key_material_is_withheld():
    redacted, status = redact_for_provider({"raw": "-----BEGIN PRIVATE KEY-----"})
    assert redacted is None
    assert status == "WITHHELD"
