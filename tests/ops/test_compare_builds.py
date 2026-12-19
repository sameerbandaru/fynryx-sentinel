import hashlib
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from compare_builds import (
    _summarize_report,
    _validate_measurement,
    canonical_test_bytes,
    classify_attempt,
    classify_comparison,
    compare,
    extract_assertion,
)
from services.regression import render_regression_test

PLAYWRIGHT = (
    __import__("pathlib").Path(__file__).resolve().parents[2]
    / "apps"
    / "web"
    / "node_modules"
    / ".bin"
    / "playwright"
)
PLAYWRIGHT_AVAILABLE = PLAYWRIGHT.exists() or PLAYWRIGHT.with_suffix(".cmd").exists()
requires_chromium = pytest.mark.skipif(
    not PLAYWRIGHT_AVAILABLE, reason="Playwright browser runner not installed"
)


def _assertion(kind="NUMERIC_EQUALS", target="#total", expected="360.00"):
    return {"kind": kind, "target": target, "expected": expected}


def _write_spec(tmp_path, name, path, assertion):
    finding = {
        "id": "f1",
        "run_id": "r1",
        "title": "Generated comparison test",
        "expected": "expected behavior",
        "actual": "observed defect",
        "verification_status": "CONFIRMED",
        "evidence_completeness": "COMPLETE",
        "expectation_status": "VALIDATED",
        "assertion": assertion,
    }
    trace = [
        {
            "tool": "navigate",
            "params": {"url": "http://example.test" + path},
            "locator": {"strategy": "role_name", "role": "button", "name": "navigate"},
            "preconditions": {},
        }
    ]
    spec = tmp_path / name
    spec.write_bytes(render_regression_test(finding, trace).encode("utf-8"))
    return spec


def _serve(mode: str):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path == "/price/360":
                value = "120.00" if mode == "broken" else "360.00"
                body = f"<html><body><p id='total'>{value}</p></body></html>".encode()
            elif parsed.path == "/price/360int":
                body = b"<html><body><p id='total'>360</p></body></html>"
            elif parsed.path == "/price/1360":
                body = b"<html><body><p id='total'>1360</p></body></html>"
            elif parsed.path == "/missing":
                body = b"<html><body><p id='other'>nothing here</p></body></html>"
            elif parsed.path == "/login":
                body = b"<html><body><p id='page'>login</p></body></html>"
            else:
                body = b"<html><body><p id='other'>unknown</p></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


@pytest.fixture(scope="module")
def page_servers():
    broken_server, broken = _serve("broken")
    fixed_server, fixed = _serve("fixed")
    yield {"broken": broken, "fixed": fixed}
    broken_server.shutdown()
    fixed_server.shutdown()


def test_classifies_broken_vs_fixed_comparison():
    assert classify_attempt({"status": "assertion_failed"}, {"status": "passed"}) == "REGRESSION"
    assert classify_attempt({"status": "passed"}, {"status": "assertion_failed"}) == "FIX_VERIFIED"
    assert classify_attempt({"status": "assertion_failed"}, {"status": "assertion_failed"}) == "BOTH_FAIL"
    assert classify_attempt({"status": "passed"}, {"status": "passed"}) == "BOTH_PASS"
    assert classify_attempt({"status": "execution_error"}, {"status": "passed"}) == "INCONCLUSIVE"
    assert classify_attempt({"status": "error"}, {"status": "passed"}) == "INCONCLUSIVE"
    assert classify_attempt({"status": "not_evaluable"}, {"status": "passed"}) == "INCONCLUSIVE"


def test_comparison_requires_consistent_attempts():
    assert (
        classify_comparison(
            [{"status": "passed"}, {"status": "passed"}],
            [{"status": "assertion_failed"}, {"status": "assertion_failed"}],
        )
        == "FIX_VERIFIED"
    )
    assert (
        classify_comparison(
            [{"status": "passed"}, {"status": "assertion_failed"}],
            [{"status": "assertion_failed"}, {"status": "assertion_failed"}],
        )
        == "INCONCLUSIVE"
    )
    assert classify_comparison([], [{"status": "passed"}]) == "INCONCLUSIVE"


def test_canonical_digest_ignores_checkout_line_endings():
    text = "line one\nline two\n"
    lf = text.encode("utf-8")
    crlf = text.replace("\n", "\r\n").encode("utf-8")
    assert canonical_test_bytes(crlf) == lf
    assert canonical_test_bytes(lf) == lf
    assert hashlib.sha256(canonical_test_bytes(crlf)).hexdigest() == hashlib.sha256(
        lf
    ).hexdigest()


def test_extract_assertion_requires_one_exact_marker():
    assertion = _assertion()
    marker = "// SENTINEL_ASSERTION: " + __import__("json").dumps(assertion)
    assert extract_assertion(marker + "\n") == assertion
    assert extract_assertion("no marker") is None
    assert extract_assertion(marker + "\n" + marker) is None
    assert extract_assertion("// SENTINEL_ASSERTION: {bad json") is None


def test_summarize_report_rejects_mixed_multiple_or_zero_results():
    result = {
        "status": "passed",
        "duration": 10,
        "errors": [],
    }
    mixed = {
        "suites": [
            {
                "specs": [
                    {"title": "a", "tests": [{"results": [result]}]},
                    {"title": "b", "tests": [{"results": [dict(result, status="failed")]}]},
                ]
            }
        ]
    }
    assert _summarize_report(mixed)["status"] == "error"
    assert "exactly 1 test result" in _summarize_report(mixed)["error"]
    assert _summarize_report({"suites": []})["status"] == "error"
    assert _summarize_report(None)["status"] == "error"


def test_validate_measurement_only_accepts_matching_structured_results():
    assertion = _assertion()
    matching = {
        "kind": "NUMERIC_EQUALS",
        "target": "#total",
        "expected": "360.00",
        "outcome": "VIOLATED",
        "actual": "120.00",
    }
    assert _validate_measurement(matching, assertion, "failed", 1)["status"] == "assertion_failed"
    assert _validate_measurement(matching, assertion, "passed", 0)["status"] == "execution_error"
    assert _validate_measurement(matching, assertion, "passed", 1)["status"] == "execution_error"
    missing = dict(matching, outcome="NOT_EVALUABLE", reason="target not found")
    result = _validate_measurement(missing, assertion, "failed", 1)
    assert result["status"] == "execution_error"
    assert "NOT_EVALUABLE" in result["error"]
    wrong = dict(matching, expected="240.00")
    assert _validate_measurement(wrong, assertion, "failed", 1)["status"] == "execution_error"
    assert _validate_measurement(None, assertion, "failed", 1)["status"] == "execution_error"
    passed_met = dict(matching, outcome="MET")
    assert _validate_measurement(passed_met, assertion, "passed", 0)["status"] == "passed"


@requires_chromium
def test_real_chromium_missing_selector_is_inconclusive(tmp_path, page_servers):
    spec = _write_spec(
        tmp_path,
        "missing.spec.ts",
        "/missing",
        _assertion(target="#missing", expected="360.00"),
    )
    result = compare(str(spec), page_servers["broken"], page_servers["fixed"], attempts=1)
    assert result["decision"] == "INCONCLUSIVE"
    run = result["candidate_runs"][0]
    assert run["status"] == "execution_error"
    assert run["measurement"]["outcome"] == "NOT_EVALUABLE"
    assert "NOT_EVALUABLE" in run["error"]


@requires_chromium
def test_real_chromium_measured_120_vs_360_is_valid_failure(tmp_path, page_servers):
    spec = _write_spec(
        tmp_path,
        "price.spec.ts",
        "/price/360",
        _assertion(expected="360.00"),
    )
    result = compare(str(spec), page_servers["broken"], page_servers["fixed"], attempts=1)
    assert result["decision"] == "REGRESSION"
    broken = result["candidate_runs"][0]
    fixed = result["reference_runs"][0]
    assert broken["status"] == "assertion_failed"
    assert broken["measurement"]["actual"] == "120.00"
    assert broken["measurement"]["expected"] == "360.00"
    assert fixed["status"] == "passed"
    assert fixed["measurement"]["actual"] == "360.00"


@requires_chromium
def test_real_chromium_numeric_and_path_equality_cases(tmp_path, page_servers):
    fixed = page_servers["fixed"]
    # 360 and 360.00 are numerically equal.
    spec = _write_spec(
        tmp_path, "eq.spec.ts", "/price/360int", _assertion(expected="360.00")
    )
    eq = compare(str(spec), fixed, fixed, attempts=1)
    assert eq["decision"] == "BOTH_PASS"
    assert eq["candidate_runs"][0]["measurement"]["actual"] == "360"

    # 1360 is not equal to 360.
    spec = _write_spec(
        tmp_path, "neq.spec.ts", "/price/1360", _assertion(expected="360.00")
    )
    neq = compare(str(spec), fixed, fixed, attempts=1)
    assert neq["decision"] == "BOTH_FAIL"
    assert neq["candidate_runs"][0]["status"] == "assertion_failed"
    assert neq["candidate_runs"][0]["measurement"]["actual"] == "1360"

    # URL path equality ignores query strings, matching the verifier.
    spec = _write_spec(
        tmp_path,
        "path.spec.ts",
        "/login?next=/home",
        _assertion(kind="URL_PATH_EQUALS", target="path", expected="/login"),
    )
    path = compare(str(spec), fixed, fixed, attempts=1)
    assert path["decision"] == "BOTH_PASS"
    assert path["candidate_runs"][0]["measurement"]["actual"] == "/login"


@requires_chromium
def test_real_chromium_both_directions_of_f01_share_stable_digest(tmp_path, page_servers):
    spec = _write_spec(
        tmp_path, "f01.spec.ts", "/price/360", _assertion(expected="360.00")
    )
    forward = compare(
        str(spec), page_servers["broken"], page_servers["fixed"], attempts=1
    )
    assert forward["decision"] == "REGRESSION"
    reverse = compare(
        str(spec), page_servers["fixed"], page_servers["broken"], attempts=1
    )
    assert reverse["decision"] == "FIX_VERIFIED"
    assert forward["test_sha256"] == reverse["test_sha256"]
    assert forward["test_sha256"] == hashlib.sha256(spec.read_bytes()).hexdigest()
    assert forward["file_unchanged"] is True
    assert forward["assertion"] == _assertion(expected="360.00")

    # CRLF checkout copy yields the same canonical digest and assertion.
    crlf = tmp_path / "f01-crlf.spec.ts"
    crlf.write_bytes(spec.read_bytes().replace(b"\n", b"\r\n"))
    assert (
        hashlib.sha256(canonical_test_bytes(crlf.read_bytes())).hexdigest()
        == forward["test_sha256"]
    )
