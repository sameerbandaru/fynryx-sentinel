from runtime.loop import run_agent


def test_loop_stops_at_action_limit(fake_ctx):
    fake_ctx.limits.max_actions = 3
    fake_ctx.provider.always("click", ref="same")
    result = run_agent(fake_ctx)
    assert fake_ctx.executed_actions == 3
    assert result.stopped_reason == "ACTION_LIMIT"


def test_repeated_action_detection_stops_loop(fake_ctx):
    fake_ctx.provider.always("click", ref="same")
    result = run_agent(fake_ctx)
    assert result.stopped_reason == "REPEATED_ACTION"


def test_cancellation_checked_before_tool_call(fake_ctx):
    fake_ctx.cancel_after = 1
    run_agent(fake_ctx)
    assert fake_ctx.executed_actions == 1


def test_no_progress_terminates(fake_ctx):
    fake_ctx.provider.always("snapshot")
    result = run_agent(fake_ctx)
    assert result.stopped_reason in {"NO_PROGRESS", "REPEATED_STATE"}
