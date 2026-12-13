import json

from security.redaction import redact_for_provider


def test_redacts_authorization_and_tokens():
    out, status = redact_for_provider(
        {"headers": {"Authorization": "Bearer abc"}, "body": "token=xyz"}
    )
    assert "abc" not in json.dumps(out) and "xyz" not in json.dumps(out)
    assert status == "REDACTED"


def test_unredactable_payload_is_withheld():
    out, status = redact_for_provider({"raw": "-----BEGIN PRIVATE KEY-----..."})
    assert out is None and status == "WITHHELD"
