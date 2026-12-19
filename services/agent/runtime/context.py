"""Production AgentContext: lease, budget, cancellation, policy, persistence."""

import json
import threading
import uuid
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

    def reserve_for_next_call(self, request=None) -> bool:
        return self._ctx.reserve_next(request)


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
        self.journey = None
        self._run_meta_cache = None
        self.action_history: list[dict] = []
        self.transcript: list[dict] = []

    def set_journey(self, journey) -> None:
        self.journey = journey

    def _run_meta(self):
        if self._run_meta_cache is None:
            from sqlalchemy import text

            self._run_meta_cache = self.db.execute(
                text("select target_url, objective from runs where id=:id"),
                {"id": self.lease.run_id},
            ).first()
        return self._run_meta_cache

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
        meta = self._run_meta()
        if meta is not None:
            system += (
                f"\nAuthorized target URL: {meta.target_url}"
                f"\nAssigned objective: {meta.objective}"
            )
        if self.role == "FUNCTIONAL" and self.journey is not None:
            routes = list(getattr(self.journey, "routes", None) or [])
            steps = list(getattr(self.journey, "steps", None) or [])
            system += (
                f"\nClaimed journey routes: {json.dumps(routes)}"
                f"\nClaimed journey steps: {json.dumps(steps, default=str)[:4000]}"
            )
        if not obs.url or obs.url == "about:blank":
            system += (
                "\nThe browser is currently on a blank page. Use navigate with the "
                "authorized target URL before inspecting or interacting with the page."
            )
        if self.action_history:
            recent = self.action_history[-12:]
            system += (
                "\nRecent actions (oldest first): "
                + json.dumps(recent, default=str)[:4000]
                + "\nThe user message below is the current page state after your previous "
                "action. Do not repeat an action that already succeeded unless the page "
                "changed. Choose the next concrete action toward the assigned objective."
            )
            if self.action_history[-1]["tool"] == "snapshot":
                system += (
                    "\nYou already have the current page state above; calling snapshot again "
                    "will not change it. Perform a click, navigate, type, select_option, "
                    "assert, or finish action instead."
                )
        messages = [{"role": "system", "content": system}]
        messages.extend(self.transcript[-20:])
        messages.append({"role": "user", "content": observation.model_dump_json()})
        return InferenceRequest(
            model=self.model,
            messages=messages,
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
        before_state = {
            "url": state.url,
            "element_present": action.params.get("ref"),
        }
        result = self.browser_ctx.act(action)
        if result.ok:
            self.trace_steps.append(
                record_step(
                    action,
                    before_state,
                    resolved_locator=getattr(result, "resolved_locator", None),
                )
            )
        call_id = f"call_{uuid.uuid4().hex[:24]}"
        self.transcript.append(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": action.tool,
                            "arguments": json.dumps(action.params, default=str),
                        },
                    }
                ],
            }
        )
        self.transcript.append(
            {
                "role": "tool",
                "tool_call_id": call_id,
                "content": json.dumps(
                    {"ok": result.ok, "error": result.error}, default=str
                ),
            }
        )
        self.action_history.append(
            {
                "tool": action.tool,
                "params": action.params,
                "ok": result.ok,
                "error": result.error,
            }
        )
        return result

    def observe_denial(self, reason) -> None:
        state = self.browser_ctx.observe()
        self.action_history.append(
            {"tool": "denied", "params": {}, "ok": False, "error": reason}
        )
        self.transcript.append(
            {
                "role": "user",
                "content": json.dumps({"policy_denied": reason}),
            }
        )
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

    def reserve_next(self, request=None) -> bool:
        from budget import BudgetExceeded, reserve

        if request is None:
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
        from sqlalchemy import text

        if self._pending_reservation is None:
            return
        actual = int(self._provider.price_usage(usage))
        settle(self.db, self._pending_reservation, actual)
        self._pending_reservation = None
        row = self.db.execute(
            text(
                """select usage from agent_executions
                   where run_id=:r and role=:role and attempt_id=:a"""
            ),
            {
                "r": self.lease.run_id,
                "role": self.role,
                "a": self.lease.attempt_id,
            },
        ).first()
        if row is not None:
            totals = dict(row.usage or {})
            totals["calls"] = int(totals.get("calls", 0)) + 1
            totals["input_tokens"] = int(totals.get("input_tokens", 0)) + usage.input_tokens
            totals["output_tokens"] = int(totals.get("output_tokens", 0)) + usage.output_tokens
            totals["cost_units"] = int(totals.get("cost_units", 0)) + actual
            self.db.execute(
                text(
                    """update agent_executions
                       set usage=cast(:u as jsonb), heartbeat_at=now()
                       where run_id=:r and role=:role and attempt_id=:a"""
                ),
                {
                    "u": json.dumps(totals),
                    "r": self.lease.run_id,
                    "role": self.role,
                    "a": self.lease.attempt_id,
                },
            )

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
