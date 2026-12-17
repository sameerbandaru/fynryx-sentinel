from agent_helpers import click, policy_snapshot
from browser.fake_engine import FakeBrowserEngine
from browser.interface import BrowserContext, BrowserEngine


def test_fake_engine_satisfies_interface():
    engine: BrowserEngine = FakeBrowserEngine(pages={"/search": {"title": "Search"}})
    ctx: BrowserContext = engine.open_context(policy_snapshot())
    assert ctx.observe().url.endswith("/search")


def test_fake_engine_act_is_deterministic():
    engine = FakeBrowserEngine(pages={"/search": {"title": "Search"}})
    ctx = engine.open_context(policy_snapshot())
    a = ctx.act(click("Search"))
    b = ctx.act(click("Search"))
    assert a == b


def test_fake_engine_reset_restores_seed_state():
    engine = FakeBrowserEngine(
        pages={"/checkout": {"total": "0.00"}},
        seeds={1: {"total": "120.00"}},
    )
    ctx = engine.open_context(policy_snapshot())
    ctx.reset_state(1)
    assert ctx.observe().text("#total") == "120.00"
