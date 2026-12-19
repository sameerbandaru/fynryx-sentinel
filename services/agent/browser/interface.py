from dataclasses import dataclass, field
from typing import Any, Protocol

from fynryx_contracts import AgentAction, RunPolicySnapshot


@dataclass(frozen=True)
class PageState:
    url: str
    dom: dict[str, Any]
    console: list[str] = field(default_factory=list)
    network: list[dict] = field(default_factory=list)

    def text(self, selector: str) -> str | None:
        key = selector.lstrip("#")
        value = self.dom.get(key, self.dom.get(selector))
        return None if value is None else str(value)

    def state_hash(self) -> str:
        return repr((self.url, self.dom))


@dataclass(frozen=True)
class ActionResult:
    ok: bool
    action: dict[str, Any]
    state_hash: str
    error: str | None = None
    resolved_locator: dict[str, Any] | None = None


class BrowserContext(Protocol):
    def observe(self) -> PageState: ...
    def act(self, action: AgentAction) -> ActionResult: ...
    def reset_state(self, seed: int) -> None: ...
    def close(self) -> None: ...


class BrowserEngine(Protocol):
    def open_context(self, policy: RunPolicySnapshot) -> BrowserContext: ...
