import json
from dataclasses import dataclass, field

from fynryx_contracts import AgentAction
from security.policy_gate import authorize

READ_ONLY_TOOLS = {"snapshot", "scroll", "wait_for", "extract"}
REPEAT_THRESHOLD = 3


def _action_key(action: AgentAction) -> str:
    return json.dumps([action.tool, action.params], sort_keys=True, default=str)


@dataclass
class AgentResult:
    stopped_reason: str
    guard: "GuardState"


@dataclass
class GuardState:
    max_actions: int
    max_depth: int
    actions: int = 0
    no_progress: int = 0
    seen_actions: set[str] = field(default_factory=set)
    seen_states: set[str] = field(default_factory=set)
    repeat_counts: dict[tuple[str, str], int] = field(default_factory=dict)

    def record(self, action, obs):
        self.actions += 1
        key = _action_key(action)
        state = obs.state_hash()
        self.seen_actions.add(key)
        self.seen_states.add(state)
        pair = (key, state)
        self.repeat_counts[pair] = self.repeat_counts.get(pair, 0) + 1
        self.no_progress = 0

    def record_no_progress(self):
        self.no_progress += 1

    def stop_reason(self, action, obs):
        pair = (_action_key(action), obs.state_hash())
        if self.repeat_counts.get(pair, 0) >= REPEAT_THRESHOLD:
            return "REPEATED_STATE" if action.tool in READ_ONLY_TOOLS else "REPEATED_ACTION"
        return None


def parse_tool_call(decision) -> AgentAction | None:
    if not decision.tool_calls:
        return None
    function = decision.tool_calls[0].get("function", {})
    name = function.get("name")
    if not name:
        return None
    try:
        params = json.loads(function.get("arguments") or "{}")
    except json.JSONDecodeError:
        return None
    if not isinstance(params, dict):
        return None
    assertion = params.pop("assertion", None)
    if assertion is not None and isinstance(assertion, dict):
        from fynryx_contracts import ObservableAssertion

        try:
            assertion = ObservableAssertion(**assertion)
        except Exception:
            return None
    return AgentAction(tool=name, params=params, assertion=assertion)


def run_agent(ctx, on_action=None):
    guard = GuardState(max_actions=ctx.limits.max_actions, max_depth=ctx.limits.max_depth)
    while guard.actions < guard.max_actions:
        if ctx.cancelled():
            return AgentResult("CANCELLED", guard)
        obs = ctx.observe()
        request = ctx.prompt(obs, ctx.tools)
        if not ctx.budget.reserve_for_next_call(request):
            return AgentResult("BUDGET_EXCEEDED", guard)
        decision = ctx.provider.complete(request)
        action = parse_tool_call(decision)
        if action is None:
            guard.record_no_progress()
            if guard.no_progress > 5:
                return AgentResult("NO_PROGRESS", guard)
            continue
        gate = authorize(ctx.mode, action, ctx.policy)
        if gate.verdict == "DENY":
            ctx.observe_denial(gate.reason)
            continue
        reason = guard.stop_reason(action, obs)
        if reason:
            return AgentResult(reason, guard)
        ctx.execute(action)
        guard.record(action, obs)
        if on_action is not None:
            on_action(action, obs)
        if action.tool == "finish":
            return AgentResult("FINISHED", guard)
    return AgentResult("ACTION_LIMIT", guard)
