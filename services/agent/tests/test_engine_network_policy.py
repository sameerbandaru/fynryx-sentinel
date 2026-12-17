"""Engine-level network policy tests (P2-1.2). Requires a real Chromium."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<html><body>ok</body></html>")

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def test_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://localhost:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture(scope="module")
def engine():
    pytest.importorskip("playwright.sync_api")
    from browser.engine import PlaywrightEngine

    engine = PlaywrightEngine(limits={"max_actions": 50})
    yield engine
    engine.close()


@pytest.fixture
def policy():
    from fynryx_contracts import RunPolicySnapshot

    return RunPolicySnapshot(
        authorized_domains=["localhost"],
        mode="SAFE_TEST",
        budget={},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def _fetch_status(ctx, url):
    return ctx._page.evaluate(
        """async (u) => {
          try { const r = await fetch(u); return r.status; }
          catch (e) { return 'blocked'; }
        }""",
        url,
    )


def test_subresource_to_metadata_endpoint_is_blocked(engine, policy, test_server):
    from agent_helpers import action

    ctx = engine.open_context(policy)
    try:
        ctx.act(action("navigate", url=test_server + "/"))
        status = _fetch_status(ctx, "http://169.254.169.254/latest/meta-data")
        assert status == "blocked"
    finally:
        ctx.close()


def test_subresource_to_private_ip_is_blocked(engine, policy, test_server):
    from agent_helpers import action

    ctx = engine.open_context(policy)
    try:
        ctx.act(action("navigate", url=test_server + "/"))
        status = _fetch_status(ctx, "http://10.0.0.5/")
        assert status == "blocked"
    finally:
        ctx.close()


def test_file_scheme_navigation_is_blocked(engine, policy, test_server):
    from agent_helpers import action

    ctx = engine.open_context(policy)
    try:
        result = ctx.act(action("navigate", url="file:///etc/passwd"))
        assert result.ok is False
    finally:
        ctx.close()
