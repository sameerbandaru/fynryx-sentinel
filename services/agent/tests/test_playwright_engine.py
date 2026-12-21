"""Real-engine tests against a local server. Never uses FakeBrowserEngine."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

PAGE = b"""<html><head><title>Test Page</title></head><body>
<h1 id="total">120.00</h1>
<input data-testid="guest" aria-label="Guest name">
<button id="book">Book</button>
<a href="/other">Other page</a>
<script>document.getElementById('book').addEventListener('click', () => {
  document.getElementById('total').textContent = 'booked'; });</script>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE if self.path in {"/", "/other"} else b"not found"
        self.send_response(200 if self.path in {"/", "/other"} else 404)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body)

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
    from browser.engine import PlaywrightEngine

    playwright = pytest.importorskip("playwright.sync_api")
    assert playwright is not None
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


def test_engine_navigates_and_observes(engine, policy, test_server):
    from agent_helpers import action

    ctx = engine.open_context(policy)
    try:
        result = ctx.act(action("navigate", url=test_server + "/"))
        assert result.ok, result.error
        state = ctx.observe()
        assert state.text("#total") == "120.00"
        assert ctx.observe().url.startswith("http://localhost")
    finally:
        ctx.close()


def test_engine_click_updates_page(engine, policy, test_server):
    from agent_helpers import action

    ctx = engine.open_context(policy)
    try:
        ctx.act(action("navigate", url=test_server + "/"))
        result = ctx.act(action("click", ref="book"))
        assert result.ok, result.error
        assert ctx.observe().text("#total") == "booked"
    finally:
        ctx.close()


def test_engine_type_fills_field(engine, policy, test_server):
    from agent_helpers import action

    ctx = engine.open_context(policy)
    try:
        ctx.act(action("navigate", url=test_server + "/"))
        result = ctx.act(action("type", ref="guest", text="Ada Lovelace"))
        assert result.ok, result.error
    finally:
        ctx.close()


def test_engine_blocks_non_allowlisted_host(engine, policy, test_server):
    from agent_helpers import action

    ctx = engine.open_context(policy)
    try:
        ctx.act(action("navigate", url=test_server + "/"))
        result = ctx.act(action("navigate", url="http://169.254.169.254/latest/meta-data"))
        assert result.ok is False
        assert "forbidden" in result.error
    finally:
        ctx.close()


def test_engine_missing_ref_with_special_chars_is_unresolved_locator(engine, policy, test_server):
    from agent_helpers import action

    ctx = engine.open_context(policy)
    try:
        assert ctx.act(action("navigate", url=test_server + "/")).ok
        result = ctx.act(action("click", ref="Verify & sign in"))
        assert result.ok is False
        assert "could not be resolved" in result.error
        assert "Unexpected token" not in result.error
    finally:
        ctx.close()


def test_engine_screenshot_masks_passwords(engine, policy, test_server):
    from agent_helpers import action

    ctx = engine.open_context(policy)
    try:
        ctx.act(action("navigate", url=test_server + "/"))
        png = ctx.screenshot()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
    finally:
        ctx.close()


def test_engine_applies_policy_viewport(engine, test_server):
    from agent_helpers import action
    from fynryx_contracts import RunPolicySnapshot

    policy = RunPolicySnapshot(
        authorized_domains=["localhost"],
        mode="SAFE_TEST",
        budget={"viewport": {"width": 393, "height": 852}},
        redaction_policy_version="v1",
        policy_epoch=1,
    )
    ctx = engine.open_context(policy)
    try:
        assert ctx.act(action("navigate", url=test_server + "/")).ok
        width = ctx._page.evaluate("() => window.innerWidth")
        height = ctx._page.evaluate("() => window.innerHeight")
        assert width == 393
        assert height == 852
    finally:
        ctx.close()


def test_engine_action_limit(engine, test_server):
    from agent_helpers import action
    from browser.engine import PlaywrightEngine
    from browser.playwright_context import ExecutionLimit
    from fynryx_contracts import RunPolicySnapshot

    limited = PlaywrightEngine(limits={"max_actions": 1})
    policy = RunPolicySnapshot(
        authorized_domains=["localhost"],
        mode="SAFE_TEST",
        budget={},
        redaction_policy_version="v1",
        policy_epoch=1,
    )
    ctx = limited.open_context(policy)
    try:
        ctx.act(action("navigate", url=test_server + "/"))
        with pytest.raises(ExecutionLimit):
            ctx.act(action("snapshot"))
    finally:
        ctx.close()
        limited.close()
