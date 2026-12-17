"""Tool execution: policy denials never reach the browser; actions record traces."""

from types import SimpleNamespace

from agent_helpers import ScriptedProvider
from browser.fake_engine import FakeBrowserEngine
from fynryx_contracts import AgentAction, ExecutionMode, RunPolicySnapshot
from runtime.context import AgentContext
from security.policy_gate import TOOL_NAMES, authorize


class _SpyEngine:
    def __init__(self):
        self._inner = FakeBrowserEngine({"/search": {"page": "search"}})
        self.acts = 0

    def open_context(self, policy):
        ctx = self._inner.open_context(policy)
        engine = self

        class _Spy:
            def observe(self):
                return ctx.observe()

            def act(self, action):
                engine.acts += 1
                return ctx.act(action)

            def reset_state(self, seed):
                ctx.reset_state(seed)

            def close(self):
                ctx.close()

        return _Spy()


def _context(db, lease, mode="SAFE_TEST"):
    policy = RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode=mode,
        budget={"limit_units": 1000},
        redaction_policy_version="v1",
        policy_epoch=1,
    )
    engine = _SpyEngine()
    provider = ScriptedProvider({"EXPLORER": [], "FUNCTIONAL": []})
    ctx = AgentContext(
        db=db,
        lease=lease,
        browser_ctx=engine.open_context(policy),
        provider=provider,
        policy=policy,
        role="EXPLORER",
        mode=ExecutionMode(mode),
        model="scripted-EXPLORER",
        limits=SimpleNamespace(max_actions=10, max_depth=5),
    )
    return ctx, engine, policy


def test_executed_action_records_replayable_trace_step(db, budgeted_lease):
    ctx, engine, _ = _context(db, budgeted_lease)
    action = AgentAction(tool="click", params={"ref": "Search", "role": "button"})
    result = ctx.execute(action)
    assert result.ok is True
    assert engine.acts == 1
    assert len(ctx.trace_steps) == 1
    step = ctx.trace_steps[0]
    assert step.tool == "click"
    assert step.params == {"ref": "Search", "role": "button"}
    assert step.locator.model_dump()["name"] == "Search"
    assert step.preconditions["url_pattern"] == "/search"
    assert step.state_ref


def test_destructive_route_denied_before_browser_execution(db, budgeted_lease):
    ctx, engine, _ = _context(db, budgeted_lease)
    action = AgentAction(
        tool="navigate", params={"url": "http://demo-booking/payment/confirm"}
    )
    result = ctx.execute(action)
    assert result.ok is False
    assert result.error.startswith("POLICY_DENIED")
    assert engine.acts == 0
    assert len(ctx.trace_steps) == 1
    assert "denied" in ctx.trace_steps[0].params


def test_observe_unknown_navigation_fails_closed(db, budgeted_lease):
    ctx, engine, _ = _context(db, budgeted_lease, mode="OBSERVE")
    action = AgentAction(
        tool="navigate", params={"url": "http://demo-booking/unknown-route"}
    )
    result = ctx.execute(action)
    assert result.ok is False
    assert "POLICY_DENIED" in result.error
    assert engine.acts == 0


def test_tool_allowlist_matches_executable_tools():
    policy = RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={},
        redaction_policy_version="v1",
        policy_epoch=1,
    )
    for tool in sorted(TOOL_NAMES):
        decision = authorize(
            ExecutionMode.SAFE_TEST, AgentAction(tool=tool, params={}), policy
        )
        assert decision.verdict == "ALLOW", tool
    for tool in ("click", "type", "select_option", "press_key"):
        decision = authorize(
            ExecutionMode.OBSERVE, AgentAction(tool=tool, params={}), policy
        )
        assert decision.verdict == "DENY", tool
