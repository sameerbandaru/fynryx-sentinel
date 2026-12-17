"""Production AgentContext: lease, budget, cancellation, policy, persistence."""

import threading
from types import SimpleNamespace

from browser.interface import ActionResult
from browser.trace import record_step
from fynryx_contracts import (
    AgentAction,
    ExecutionMode,
    InferenceRequest,
    InferenceUsage,
)
from security.policy_gate import authorize
from sentinel_runtime.leases import heartbeat

from runtime.observation import build_observation
from runtime.prompts import TOOL_SCHEMA, explorer_system_prompt, functional_system_prompt


class _SettlingProvider:
    """Wraps the provider so every call settles its budget reservation."""

    def __init__(self, provider, ctx):
        self._provider = provider
        self._ctx = ctx

    def complete(self, request):
        try:
            response = self._provider.complete(request)
        except Exception:
            self._ctx.mark_pending_uncertain()
            raise
        self._ctx.settle_last(response.usage)
        return response

    def capabilities(self):
        return self._provider.capabilities()


class _BudgetGate:
    def __init__(self, ctx):
        self._ctx = ctx

    def reserve_for_next_call(self) -> bool:
        return self._ctx.reserve_next()


class AgentContext:
    def __init__(
        self,
        *,
        db,
        lease,
        browser_ctx,
        provider,
        policy,
        role: str,
        mode: ExecutionMode,
        model: str,
        max_output_tokens: int = 2000,
        run_budget_kind: str = "inference",
        limits=None,
    ):
        self.db = db
        self.lease = lease
        self.browser_ctx = browser_ctx
        self.policy = policy
        self.role = role
        self.mode = mode
        self.model = model
        self.max_output_tokens = max_output_tokens
        self.run_budget_kind = run_budget_kind
        budget = policy.budget or {}
        self.limits = limits or SimpleNamespace(
            max_actions=int(budget.get("max_actions", 100)),
            max_depth=int(budget.get("max_depth", 20)),
        )
        self.tools: list[dict] = list(TOOL_SCHEMA)
        self.trace_steps: list = []
        self._pending_reservation = None
        self._lock = threading.Lock()
        self.provider = _SettlingProvider(provider, self)
        self.budget = _BudgetGate(self)
        self._provider = provider

    # -- loop protocol -------------------------------------------------------
    def cancelled(self) -> bool:
        from sqlalchemy import text

        value = self.db.execute(
            text("select cancel_requested from runs where id=:id"),
            {"id": self.lease.run_id},
        ).scalar()
        return bool(value)

    def observe(self):
        self.heartbeat()
        return self.browser_ctx.observe()

    def prompt(self, obs, tools):
        observation = build_observation(
            {"url": obs.url, "dom": str(obs.dom)},
            budget=self.remaining_budget(),
        )
        system = (
            functional_system_prompt()
            if self.role == "FUNCTIONAL"
            else explorer_system_prompt()
        )
        return InferenceRequest(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": observation.model_dump_json()},
            ],
            tools=tools,
            max_output_tokens=self.max_output_tokens,
        )

    def execute(self, action: AgentAction):
        state = self.browser_ctx.observe()
        gate = authorize(self.mode, action, self._policy_with_route(state.url))
        if gate.verdict == "DENY":
            self.observe_denial(gate.reason)
            return ActionResult(
                ok=False,
                action=action.model_dump(),
                state_hash=state.state_hash(),
                error=f"POLICY_DENIED: {gate.reason}",
            )
        step = record_step(
            action,
            {
                "url": state.url,
                "element_present": action.params.get("ref"),
            },
        )
        self.trace_steps.append(step)
        return self.browser_ctx.act(action)

    def observe_denial(self, reason) -> None:
        state = self.browser_ctx.observe()
        self.trace_steps.append(
            record_step(
                AgentAction(tool="snapshot", params={"denied": reason}),
                {"url": state.url, "element_present": None},
            )
        )

    # -- budget ---------------------------------------------------------------
    def remaining_budget(self) -> int:
        from sqlalchemy import text

        row = self.db.execute(
            text(
                """select budget_limit_units - budget_spent_units - budget_reserved_units
                   from runs where id=:id"""
            ),
            {"id": self.lease.run_id},
        ).scalar()
        return int(row or 0)

    def reserve_next(self) -> bool:
        from budget import BudgetExceeded, reserve

        request = InferenceRequest(
            model=self.model,
            messages=[],
            max_output_tokens=self.max_output_tokens,
        )
        try:
            estimate = self._provider.estimate_max_cost(request)
        except Exception:
            estimate = self.max_output_tokens
        try:
            reservation = reserve(
                self.db, str(self.lease.run_id), "inference", int(estimate)
            )
        except BudgetExceeded:
            return False
        self._pending_reservation = reservation
        return True

    def settle_last(self, usage: InferenceUsage) -> None:
        from budget import settle

        if self._pending_reservation is None:
            return
        actual = self._provider.price_usage(usage)
        settle(self.db, self._pending_reservation, int(actual))
        self._pending_reservation = None

    def mark_pending_uncertain(self) -> None:
        from budget import mark_uncertain

        if self._pending_reservation is None:
            return
        mark_uncertain(self.db, self._pending_reservation)
        self._pending_reservation = None

    # -- lease ------------------------------------------------------------------
    def heartbeat(self) -> None:
        heartbeat(self.db, self.lease)

    def _policy_with_route(self, url: str):
        from urllib.parse import urlsplit

        budget = dict(self.policy.budget or {})
        budget.setdefault("route", urlsplit(url).path if url else "")
        return self.policy.model_copy(update={"budget": budget})
