from types import SimpleNamespace

from agent_helpers import ScriptedProvider
from browser.fake_engine import FakeBrowserEngine
from fynryx_contracts import ExecutionMode, RunPolicySnapshot
from runtime.context import AgentContext
from runtime.explorer import ExplorerAgent
from runtime.journeys import publish_journey


def _policy():
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={"limit_units": 1000},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def _context(db, lease, role, provider, engine, limits=None):
    policy = _policy()
    return AgentContext(
        db=db,
        lease=lease,
        browser_ctx=engine.open_context(policy),
        provider=provider,
        policy=policy,
        role=role,
        mode=ExecutionMode.SAFE_TEST,
        model=provider.model_for(role),
        limits=limits,
    )


def test_explorer_publishes_journeys_incrementally_and_stops(db, budgeted_lease):
    provider = ScriptedProvider(
        {
            "EXPLORER": [
                ("navigate", {"url": "http://demo-booking/search"}),
                ("navigate", {"url": "http://demo-booking/results"}),
                ("finish", {"summary": "done"}),
            ]
        }
    )
    engine = FakeBrowserEngine({"/search": {"page": "search"}})
    ctx = _context(db, budgeted_lease, "EXPLORER", provider, engine)
    result = ExplorerAgent(
        lambda trace: publish_journey(db, budgeted_lease, trace)
    ).run(ctx)
    db.commit()

    assert result.stopped_reason == "FINISHED"
    rows = db.execute(
        """select routes from journeys where run_id=:r
           order by jsonb_array_length(routes), routes""",
        {"r": budgeted_lease.run_id},
    ).fetchall()
    assert [row.routes for row in rows] == [
        ["http://demo-booking/search"],
        ["http://demo-booking/search", "http://demo-booking/results"],
    ]


def test_explorer_stops_at_action_limit(db, budgeted_lease):
    provider = ScriptedProvider(
        {
            "EXPLORER": [
                ("navigate", {"url": "http://demo-booking/search"}),
            ]
            * 4
        }
    )
    engine = FakeBrowserEngine({"/search": {"page": "search"}})
    ctx = _context(
        db,
        budgeted_lease,
        "EXPLORER",
        provider,
        engine,
        limits=SimpleNamespace(max_actions=2, max_depth=3),
    )
    result = ExplorerAgent(
        lambda trace: publish_journey(db, budgeted_lease, trace)
    ).run(ctx)
    assert result.stopped_reason == "ACTION_LIMIT"
    assert result.guard.actions == 2
