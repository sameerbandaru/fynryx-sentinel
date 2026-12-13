from pydantic import BaseModel

from security.redaction import redact_for_provider


class Observation(BaseModel):
    url: str = ""
    dom: str = ""
    console: list[str] = []
    network: list[dict] = []
    budget_remaining: int = 0
    screenshot: str | None = None


def build_observation(page_state, budget):
    redacted, _status = redact_for_provider(page_state)
    if redacted is None:
        return Observation(dom="[WITHHELD]", budget_remaining=budget)
    return Observation(
        url=str(redacted.get("url", "")),
        dom=str(redacted.get("dom", "")),
        console=redacted.get("console", []),
        network=redacted.get("network", []),
        budget_remaining=budget,
    )
