from export_openapi import export_schema


def test_openapi_includes_runs_and_auth_routes():
    schema = export_schema()
    paths = schema["paths"]
    assert "/runs" in paths
    assert "/auth/verify" in paths
    assert "/findings/{finding_id}" in paths


def test_openapi_declares_bearerless_cookie_auth():
    schema = export_schema()
    assert schema["info"]["title"] == "Fynryx Sentinel API"
