import pytest
from fynryx_contracts import AgentAction, RunPolicySnapshot
from support.mobile_fixture import serve_mobile_fixture


@pytest.fixture
def browser_engine():
    pytest.importorskip("playwright.sync_api")
    from browser.engine import PlaywrightEngine

    engine = PlaywrightEngine(limits={"action_timeout_ms": 5000})
    yield engine
    engine.close()


@pytest.fixture
def fixture_server():
    server, url = serve_mobile_fixture()
    yield url
    server.shutdown()


def _policy():
    return RunPolicySnapshot(
        authorized_domains=["localhost"],
        mode="SAFE_TEST",
        budget={},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def test_covered_button_detected_by_actual_hit_testing(browser_engine, fixture_server):
    ctx = browser_engine.open_context(_policy())
    try:
        result = ctx.act(
            AgentAction(
                tool="navigate", params={"url": fixture_server + "/mobile"}
            )
        )
        assert result.ok, result.error
        controls = ctx.observe().dom["_controls"]
        by_label = {item["label"]: item for item in controls}
        covered = by_label["Covered Action"]
        assert covered["hit_ok"] is False
        assert covered["covered_by"] == "overlay"
        assert by_label["Tiny"]["small_tap"] is True
        assert by_label["Tiny"]["height"] < 44
        clipped = by_label["Clipped"]
        assert clipped["clipped"] is True
    finally:
        ctx.close()


def test_keyboard_activation_works(browser_engine, fixture_server):
    ctx = browser_engine.open_context(_policy())
    try:
        assert ctx.act(
            AgentAction(tool="navigate", params={"url": fixture_server + "/mobile"})
        ).ok
        result = ctx.act(
            AgentAction(tool="press_key", params={"key": "Enter"})
        )
        assert result.ok, result.error
        assert ctx.observe().text("#status") == "activated"
    finally:
        ctx.close()


def test_failed_refresh_preserves_existing_content(browser_engine, fixture_server):
    ctx = browser_engine.open_context(_policy())
    try:
        assert ctx.act(
            AgentAction(tool="navigate", params={"url": fixture_server + "/recovery"})
        ).ok
        assert ctx.observe().text("#content") == "existing data"
        result = ctx.act(
            AgentAction(tool="click", params={"ref": "Refresh"})
        )
        assert result.ok, result.error
        state = ctx.observe()
        assert state.text("#error") == "refresh failed"
        assert state.text("#content") == "existing data"
    finally:
        ctx.close()
