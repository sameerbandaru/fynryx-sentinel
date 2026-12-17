"""Browser container CDP server: token-gated proxy in front of Chromium."""

import os
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SERVER_JS = ROOT / "services" / "agent" / "browser" / "server.js"
TOKEN = "test-cdp-token"
PAGE = b"<html><head><title>CDP Page</title></head><body><h1 id='t'>hello</h1></body></html>"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _chrome_path():
    if os.environ.get("CHROME_PATH"):
        return os.environ["CHROME_PATH"]
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
    if not base.is_dir():
        return None
    for entry in sorted(base.glob("chromium-*"), reverse=True):
        for rel in ("chrome-win64/chrome.exe", "chrome-win/chrome.exe", "chrome-linux/chrome"):
            candidate = entry / rel
            if candidate.is_file():
                return str(candidate)
    for rel in ("/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome"):
        if Path(rel).is_file():
            return rel
    return None


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


def _status(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except Exception:
        return None


@pytest.fixture(scope="module")
def cdp_server():
    chrome = _chrome_path()
    if not chrome or not SERVER_JS.is_file():
        pytest.skip("local Chromium or server.js unavailable")
    port = _free_port()
    debug_port = _free_port()
    env = {
        **os.environ,
        "CDP_TOKEN": TOKEN,
        "CDP_PORT": str(port),
        "CDP_DEBUG_PORT": str(debug_port),
        "CHROME_PATH": chrome,
    }
    proc = subprocess.Popen(
        ["node", str(SERVER_JS)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 30
        while time.time() < deadline:
            if _status(f"{base}/{TOKEN}/json/version") == 200:
                break
            if proc.poll() is not None:
                raise RuntimeError(proc.stderr.read().decode(errors="ignore"))
            time.sleep(0.25)
        else:
            raise RuntimeError("CDP proxy did not become ready")
        yield base, port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


def test_cdp_requires_token(cdp_server):
    base, _ = cdp_server
    assert _status(f"{base}/json/version") == 401
    assert _status(f"{base}/json/version?token=wrong") == 401
    assert _status(f"{base}/{TOKEN}/json/version") == 200


def test_engine_connects_over_tokenized_cdp_and_observes(cdp_server, monkeypatch):
    base, port = cdp_server
    monkeypatch.setenv("CDP_TOKEN", TOKEN)
    from agent_helpers import action
    from browser.engine import PlaywrightEngine
    from fynryx_contracts import RunPolicySnapshot

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        policy = RunPolicySnapshot(
            authorized_domains=["localhost"],
            mode="SAFE_TEST",
            budget={},
            redaction_policy_version="v1",
            policy_epoch=1,
        )
        engine = PlaywrightEngine(cdp_url=f"http://localhost:{port}")
        ctx = engine.open_context(policy)
        try:
            result = ctx.act(action("navigate", url=f"http://localhost:{server.server_address[1]}/"))
            assert result.ok, result.error
            state = ctx.observe()
            assert state.text("#t") == "hello"
        finally:
            ctx.close()
            engine.close()
    finally:
        server.shutdown()
