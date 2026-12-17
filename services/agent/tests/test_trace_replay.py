from agent_helpers import action, step_with_precondition
from browser.trace import record_step, replay_step


def test_trace_step_has_preconditions_and_state_ref():
    step = record_step(action("click", ref="book"), {"url": "/search", "element_present": "Book"})
    assert step.preconditions["url_pattern"] == "/search"
    assert step.state_ref


def test_replay_fails_as_execution_failure_when_precondition_missing(page):
    result = replay_step(page, step_with_precondition("Book"), fresh_context=True)
    assert result == "EXECUTION_FAILED"
