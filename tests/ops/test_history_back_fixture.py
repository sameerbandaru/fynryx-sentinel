import pytest
from compare_builds import compare
from services.regression import render_regression_test
from support.history_fixture import serve_history_fixture

PLAYWRIGHT = (
    __import__("pathlib").Path(__file__).resolve().parents[2]
    / "apps"
    / "web"
    / "node_modules"
    / ".bin"
    / "playwright"
)
requires_chromium = pytest.mark.skipif(
    not (PLAYWRIGHT.exists() or PLAYWRIGHT.with_suffix(".cmd").exists()),
    reason="Playwright browser runner not installed",
)


def _spec(tmp_path):
    finding = {
        "id": "signin-back",
        "run_id": "r1",
        "title": "One Back from Sign In returns to landing",
        "expected": "one Back returns to /",
        "actual": "one Back remains on /login",
        "verification_status": "CONFIRMED",
        "evidence_completeness": "COMPLETE",
        "expectation_status": "VALIDATED",
        "assertion": {"kind": "URL_PATH_EQUALS", "target": "path", "expected": "/"},
    }
    trace = [
        {
            "tool": "navigate",
            "params": {"url": "http://example.test/"},
            "locator": {"strategy": "role_name", "role": "button", "name": "navigate"},
            "preconditions": {},
        },
        {
            "tool": "click",
            "params": {"ref": "Sign In"},
            "locator": {"strategy": "role_name", "role": "link", "name": "Sign In"},
            "preconditions": {},
        },
        {
            "tool": "back",
            "params": {},
            "locator": {"strategy": "role_name", "role": "button", "name": "back"},
            "preconditions": {},
        },
    ]
    spec = tmp_path / "signin-back.spec.ts"
    spec.write_bytes(render_regression_test(finding, trace).encode("utf-8"))
    return spec


@requires_chromium
def test_synthetic_history_defect_detected_and_fix_verified(tmp_path):
    broken_server, broken_url = serve_history_fixture(duplicate=True)
    fixed_server, fixed_url = serve_history_fixture(duplicate=False)
    try:
        spec = _spec(tmp_path)
        forward = compare(str(spec), broken_url, fixed_url, attempts=2)
        assert forward["decision"] == "REGRESSION"
        assert [r["status"] for r in forward["candidate_runs"]] == [
            "assertion_failed",
            "assertion_failed",
        ]
        assert [r["status"] for r in forward["reference_runs"]] == [
            "passed",
            "passed",
        ]
        reverse = compare(str(spec), fixed_url, broken_url, attempts=2)
        assert reverse["decision"] == "FIX_VERIFIED"
        assert forward["test_sha256"] == reverse["test_sha256"]
    finally:
        broken_server.shutdown()
        fixed_server.shutdown()
