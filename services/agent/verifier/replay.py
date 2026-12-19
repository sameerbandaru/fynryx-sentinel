from verifier.assertions import evaluate
from verifier.matrix import AttemptOutcome


def replay(trace, assertion, page, fresh_context=True):
    try:
        for step in trace.steps:
            if step.tool == "navigate":
                page.goto(step.params.get("path"))
        result = evaluate(assertion, page)
    except Exception:
        return AttemptOutcome.EXECUTION_FAILED
    if result.violated:
        return AttemptOutcome.REPRODUCED
    if result.met:
        return AttemptOutcome.NOT_REPRODUCED
    return AttemptOutcome.EXECUTION_FAILED
