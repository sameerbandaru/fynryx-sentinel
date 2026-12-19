"""Functional agent: claim journeys, exercise them, emit candidate findings."""

from fynryx_contracts import FindingCandidate, FindingCategory
from verifier.assertions import PageStateAdapter, evaluate

from runtime.loop import run_agent


class FunctionalAgent:
    def __init__(self, claim_journey, emit_candidate):
        self._claim = claim_journey
        self._emit = emit_candidate

    def run(self, ctx):
        def on_action(action, obs):
            if action.tool != "assert" or action.assertion is None:
                return
            assertion = action.assertion
            evaluation = evaluate(assertion, PageStateAdapter(obs))
            if not evaluation.violated:
                return  # expectation met or not evaluable: no candidate emitted
            actual = evaluation.actual
            expected = assertion.expected
            candidate = FindingCandidate(
                category=FindingCategory.FUNCTIONAL,
                title=action.params.get("title", f"{assertion.target} mismatch"),
                expected=action.params.get("expected", f"{assertion.target} contains {expected}"),
                actual=action.params.get("actual", f"observed: {actual!r}"),
                assertion=assertion,
                trace=list(getattr(ctx, "trace_steps", [])),
                routes=[obs.url],
                failure_signature=action.params.get(
                    "failure_signature", f"{assertion.kind}:{assertion.target}:{expected}:{actual}"
                ),
            )
            self._emit(candidate)

        journey = self._claim() if callable(self._claim) else None
        if journey is not None and hasattr(ctx, "set_journey"):
            ctx.set_journey(journey)
        result = run_agent(ctx, on_action=on_action)
        return result, journey
