from verifier.assertions import evaluate
from verifier.matrix import AttemptOutcome


def replay(trace, assertion, page, fresh_context=True):
    try:
        for step in trace.steps:
            if step.tool == "navigate":
                page.goto(step.params.get("path"))
        # The candidate assertion states the expected behavior that failed when the
        # finding was emitted. The defect is reproduced when the replay fails it again.
        reproduced = not evaluate(assertion, page)
    except Exception:
        return AttemptOutcome.EXECUTION_FAILED
    return AttemptOutcome.REPRODUCED if reproduced else AttemptOutcome.NOT_REPRODUCED
