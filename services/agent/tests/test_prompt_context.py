from types import SimpleNamespace

from agent_helpers import ScriptedProvider
from browser.fake_engine import FakeBrowserEngine
from fynryx_contracts import AgentAction, ExecutionMode, RunPolicySnapshot
from runtime.context import AgentContext
from runtime.prompts import TOOL_SCHEMA


def _context(db, lease, role="EXPLORER", provider=None):
    policy = RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={"limit_units": 1000},
        redaction_policy_version="v1",
        policy_epoch=1,
    )
    provider = provider or ScriptedProvider({"EXPLORER": [], "FUNCTIONAL": []})
    return AgentContext(
        db=db,
        lease=lease,
        browser_ctx=FakeBrowserEngine({"/search": {"page": "search"}}).open_context(policy),
        provider=provider,
        policy=policy,
        role=role,
        mode=ExecutionMode.SAFE_TEST,
        model=provider.model_for(role),
    )


def test_prompt_includes_target_objective_and_blank_page_guidance(db, budgeted_lease):
    ctx = _context(db, budgeted_lease)
    request = ctx.prompt(SimpleNamespace(url="about:blank", dom={}), TOOL_SCHEMA)
    system = request.messages[0]["content"]
    assert "http://demo-booking" in system
    assert "Assigned objective: test" in system
    assert "blank page" in system.lower()
    assert request.tools == TOOL_SCHEMA


def test_prompt_includes_claimed_journey_for_functional_agent(db, budgeted_lease):
    ctx = _context(db, budgeted_lease, role="FUNCTIONAL")
    ctx.set_journey(
        SimpleNamespace(
            routes=["http://demo-booking/checkout"],
            steps=[{"tool": "navigate", "params": {"url": "http://demo-booking/checkout"}}],
        )
    )
    request = ctx.prompt(ctx.observe(), TOOL_SCHEMA)
    system = request.messages[0]["content"]
    assert "Claimed journey routes" in system
    assert "http://demo-booking/checkout" in system


def test_execute_records_transcript_and_action_history(db, budgeted_lease):
    ctx = _context(db, budgeted_lease)
    result = ctx.execute(AgentAction(tool="snapshot", params={}))
    assert result.ok is True
    assert ctx.action_history[-1]["tool"] == "snapshot"
    assert ctx.transcript[-2]["role"] == "assistant"
    assert ctx.transcript[-1]["role"] == "tool"
    assert ctx.transcript[-1]["tool_call_id"] == ctx.transcript[-2]["tool_calls"][0]["id"]
    request = ctx.prompt(ctx.observe(), TOOL_SCHEMA)
    assert request.messages[1]["role"] == "assistant"
    assert request.messages[2]["role"] == "tool"


def test_provider_usage_accumulates_on_agent_execution(db, budgeted_lease):
    db.execute(
        """insert into agent_executions (id, run_id, role, state, attempt_id, usage)
           values (gen_random_uuid(), :r, 'EXPLORER', 'RUNNING', :a, '{}'::jsonb)""",
        {"r": budgeted_lease.run_id, "a": budgeted_lease.attempt_id},
    )
    db.commit()
    ctx = _context(db, budgeted_lease)
    request = ctx.prompt(ctx.observe(), TOOL_SCHEMA)
    assert ctx.budget.reserve_for_next_call(request) is True
    ctx.provider.complete(request)
    row = db.execute(
        """select usage from agent_executions
           where run_id=:r and role='EXPLORER'""",
        {"r": budgeted_lease.run_id},
    ).first()
    assert row.usage["calls"] == 1
    assert row.usage["input_tokens"] == 1
    assert row.usage["output_tokens"] == 1
    assert row.usage["cost_units"] == 2
