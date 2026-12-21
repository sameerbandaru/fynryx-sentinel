import io
import json
import urllib.error

import pytest
from agent_helpers import policy_snapshot
from browser import anchor_engine
from browser.anchor_engine import AnchorBrowserEngine, AnchorError, AnchorSessionClient


class _Response:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._payload


def test_anchor_client_creates_and_ends_session(monkeypatch):
    seen = []

    def fake_urlopen(request, timeout):
        seen.append(
            {
                "url": request.full_url,
                "method": request.get_method(),
                "headers": {k.lower(): v for k, v in request.header_items()},
                "body": json.loads(request.data.decode("utf-8")) if request.data else None,
                "timeout": timeout,
            }
        )
        if request.get_method() == "POST":
            return _Response(
                {"data": {"id": "session-1", "cdp_url": "wss://anchor.example/cdp/secret"}}
            )
        return _Response({})

    monkeypatch.setattr(anchor_engine.urllib.request, "urlopen", fake_urlopen)
    client = AnchorSessionClient(
        api_key="anchor-secret",
        base_url="https://api.anchor.test/",
        timeout=12,
        session_config={"session": {"proxy": {"active": True}}},
    )
    session = client.create_session()
    assert session == {"id": "session-1", "cdp_url": "wss://anchor.example/cdp/secret"}
    assert seen[0]["url"] == "https://api.anchor.test/v1/sessions"
    assert seen[0]["method"] == "POST"
    assert seen[0]["headers"]["anchor-api-key"] == "anchor-secret"
    assert seen[0]["body"] == {"session": {"proxy": {"active": True}}}
    assert seen[0]["timeout"] == 12

    client.end_session("session/with space")
    assert seen[1]["url"] == "https://api.anchor.test/v1/sessions/session%2Fwith%20space"
    assert seen[1]["method"] == "DELETE"


def test_anchor_client_accepts_top_level_session_shape_and_ignores_404_cleanup(monkeypatch):
    responses = [
        {"id": "s2", "cdp_url": "wss://anchor.example/cdp/2"},
        urllib.error.HTTPError(
            "https://api.anchor.test/v1/sessions/s2",
            404,
            "not found",
            hdrs=None,
            fp=io.BytesIO(b'{"error":"gone"}'),
        ),
    ]

    def fake_urlopen(request, timeout):
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return _Response(response)

    monkeypatch.setattr(anchor_engine.urllib.request, "urlopen", fake_urlopen)
    client = AnchorSessionClient(api_key="key", base_url="https://api.anchor.test")
    assert client.create_session()["id"] == "s2"
    client.end_session("s2")


def test_anchor_client_errors_do_not_leak_api_key_or_cdp(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            401,
            "unauthorized",
            hdrs=None,
            fp=io.BytesIO(b'{"error":"bad key"}'),
        )

    monkeypatch.setattr(anchor_engine.urllib.request, "urlopen", fake_urlopen)
    client = AnchorSessionClient(api_key="super-secret-key", base_url="https://api.anchor.test")
    with pytest.raises(AnchorError) as exc:
        client.create_session()
    assert exc.value.status == 401
    assert "super-secret-key" not in str(exc.value)


def test_anchor_client_config_validation(monkeypatch):
    monkeypatch.delenv("ANCHORBROWSER_API_KEY", raising=False)
    with pytest.raises(AnchorError, match="ANCHORBROWSER_API_KEY"):
        AnchorSessionClient()
    with pytest.raises(AnchorError, match="must start with"):
        AnchorSessionClient(api_key="k", base_url="ftp://bad")
    monkeypatch.setenv("ANCHOR_SESSION_CONFIG_JSON", "{not json")
    with pytest.raises(AnchorError, match="valid JSON"):
        AnchorSessionClient(api_key="k", base_url="https://api.anchor.test")
    monkeypatch.setenv("ANCHOR_SESSION_CONFIG_JSON", "[]")
    with pytest.raises(AnchorError, match="JSON object"):
        AnchorSessionClient(api_key="k", base_url="https://api.anchor.test")
    with pytest.raises(AnchorError, match="JSON object"):
        AnchorSessionClient(api_key="k", base_url="https://api.anchor.test", session_config=[])


class _FakeClient:
    def __init__(self):
        self.created = []
        self.ended = []
        self.fail_end = False

    def create_session(self):
        session = {
            "id": f"s{len(self.created) + 1}",
            "cdp_url": f"wss://anchor.example/cdp/{len(self.created) + 1}",
        }
        self.created.append(session)
        return session

    def end_session(self, session_id):
        if self.fail_end:
            raise RuntimeError("cleanup failed")
        self.ended.append(session_id)


class _FakePage:
    def __init__(self):
        self.viewport = None
        self.timeout = None

    def set_viewport_size(self, viewport):
        self.viewport = viewport

    def set_default_timeout(self, timeout):
        self.timeout = timeout


class _FakeInner:
    instances = []

    def __init__(self, page, policy, limits, verifier_token=None, reset_url=None):
        self.page = page
        self.closed = False
        self.instances.append(self)

    def observe(self):
        return "observed"

    def act(self, action):
        return "acted"

    def reset_state(self, seed):
        return True

    def screenshot(self, mask_refs=None):
        return b"png"

    def close(self):
        self.closed = True


def test_anchor_engine_creates_isolated_sessions_and_cleans_up(monkeypatch):
    _FakeInner.instances = []
    monkeypatch.setattr(anchor_engine, "PlaywrightContext", _FakeInner)
    client = _FakeClient()
    closed = []
    pages = []

    def connector(cdp_url, policy):
        page = _FakePage()
        pages.append((cdp_url, page))
        return page, lambda: closed.append(cdp_url)

    engine = AnchorBrowserEngine(client=client, connector=connector, limits={"action_timeout_ms": 1234})
    policy = policy_snapshot()
    ctx1 = engine.open_context(policy)
    ctx2 = engine.open_context(policy)
    assert len(client.created) == 2
    assert pages[0][0] != pages[1][0]
    assert pages[0][1].timeout == 1234
    assert ctx1.observe() == "observed"
    assert ctx1.act(None) == "acted"
    assert ctx1.reset_state(1) is True
    assert ctx1.screenshot() == b"png"

    ctx1.close()
    ctx1.close()  # idempotent
    assert _FakeInner.instances[0].closed is True
    assert closed == ["wss://anchor.example/cdp/1"]
    assert client.ended == ["s1"]
    assert _FakeInner.instances[1].closed is False
    assert client.ended == ["s1"]

    ctx2.close()
    assert client.ended == ["s1", "s2"]
    assert closed == ["wss://anchor.example/cdp/1", "wss://anchor.example/cdp/2"]

    # Engine shutdown also ends contexts the caller forgot to close.
    ctx3 = engine.open_context(policy)
    assert len(client.created) == 3
    engine.close()
    assert ctx3._closed is True
    assert client.ended == ["s1", "s2", "s3"]
    assert closed[-1] == "wss://anchor.example/cdp/3"


def test_anchor_engine_ends_session_when_connect_fails(monkeypatch):
    monkeypatch.setattr(anchor_engine, "PlaywrightContext", _FakeInner)
    client = _FakeClient()

    def failing_connector(cdp_url, policy):
        raise RuntimeError("cdp connect failed")

    engine = AnchorBrowserEngine(client=client, connector=failing_connector)
    with pytest.raises(RuntimeError, match="cdp connect failed"):
        engine.open_context(policy_snapshot())
    assert client.created[0]["id"] == "s1"
    assert client.ended == ["s1"]


def test_build_browser_engine_selects_provider(monkeypatch):
    from browser.engine import PlaywrightEngine, build_browser_engine

    monkeypatch.delenv("BROWSER_PROVIDER", raising=False)
    assert isinstance(build_browser_engine(), PlaywrightEngine)
    monkeypatch.setenv("BROWSER_PROVIDER", "local")
    assert isinstance(build_browser_engine(), PlaywrightEngine)
    monkeypatch.setenv("BROWSER_PROVIDER", "anchor")
    monkeypatch.setenv("ANCHORBROWSER_API_KEY", "anchor-key")
    assert isinstance(build_browser_engine(), AnchorBrowserEngine)
    monkeypatch.setenv("BROWSER_PROVIDER", "unknown")
    with pytest.raises(ValueError, match="unsupported BROWSER_PROVIDER"):
        build_browser_engine()
