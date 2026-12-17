from agent_helpers import ScriptedProvider, trace
from browser.fake_engine import FakeBrowserEngine
from fynryx_contracts import ExecutionMode, RunPolicySnapshot
from runtime.context import AgentContext
from runtime.findings import emit_candidate
from runtime.functional import FunctionalAgent
from runtime.journeys import claim_journey, publish_journey

ASSERT_PARAMS = {
    "assertion": {
        "kind": "TEXT_CONTAINS",
        "target": "#total",
        "expected": "360.00",
    },
    "title": "Total is not recomputed after seat count changes",
    "expected": "total equals fare times seats",
    "actual": "total stayed at 120.00 after selecting 3 seats",
}


def _policy():
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={"limit_units": 1000},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def _context(db, lease, role, provider, engine):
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
    )


def test_functional_claims_journey_exercises_form_and_emits_candidate(db, budgeted_lease):
    publish_journey(db, budgeted_lease, trace("http://demo-booking/checkout"))
    db.commit()
    provider = ScriptedProvider(
        {
            "FUNCTIONAL": [
                ("navigate", {"url": "http://demo-booking/checkout"}),
                ("select_option", {"ref": "Seats", "value": "3"}),
                ("assert", ASSERT_PARAMS),
                ("finish", {"summary": "done"}),
            ]
        }
    )
    engine = FakeBrowserEngine(
        {"http://demo-booking/checkout": {"total": "120.00"}}
    )
    emitted = []

    def emit(candidate):
        emitted.append(candidate)
        emit_candidate(db, budgeted_lease, candidate)

    ctx = _context(db, budgeted_lease, "FUNCTIONAL", provider, engine)
    agent = FunctionalAgent(lambda: claim_journey(db, budgeted_lease), emit)
    result, journey = agent.run(ctx)
    db.commit()

    assert result.stopped_reason == "FINISHED"
    assert journey is not None
    assert journey.routes == ["http://demo-booking/checkout"]
    assert len(emitted) == 1
    assert len(emitted[0].trace) >= 2
    rows = db.execute(
        """select assertion, failure_signature, elements from findings
           where run_id=:r""",
        {"r": budgeted_lease.run_id},
    ).fetchall()
    assert len(rows) == 1
    assert rows[0].assertion["kind"] == "TEXT_CONTAINS"
    assert rows[0].assertion["expected"] == "360.00"
    assert rows[0].failure_signature
    assert rows[0].elements == ["#total"]


def test_equivalent_functional_candidates_merge(db, budgeted_lease):
    publish_journey(db, budgeted_lease, trace("http://demo-booking/checkout"))
    db.commit()
    engine = FakeBrowserEngine(
        {"http://demo-booking/checkout": {"total": "120.00"}}
    )
    for _ in range(2):
        provider = ScriptedProvider(
            {
                "FUNCTIONAL": [
                    ("navigate", {"url": "http://demo-booking/checkout"}),
                    ("assert", ASSERT_PARAMS),
                    ("finish", {"summary": "done"}),
                ]
            }
        )
        ctx = _context(db, budgeted_lease, "FUNCTIONAL", provider, engine)
        FunctionalAgent(
            lambda: claim_journey(db, budgeted_lease),
            lambda candidate: emit_candidate(db, budgeted_lease, candidate),
        ).run(ctx)
    db.commit()
    count = db.scalar(
        "select count(*) from findings where run_id=:r",
        {"r": budgeted_lease.run_id},
    )
    assert count == 1
