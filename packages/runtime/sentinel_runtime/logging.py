import json
import re
from contextvars import ContextVar

correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)

_SENSITIVE_KEY = re.compile(
    r"(authorization|cookie|set-cookie|token|secret|password|api[-_]?key)", re.I
)
_SECRET_VALUE = re.compile(r"(bearer\s+)\S+", re.I)


def scrub(value):
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if _SENSITIVE_KEY.search(key) else scrub(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, str):
        return _SECRET_VALUE.sub(r"\1[REDACTED]", value)
    return value


def log_event(event: str, **fields) -> None:
    payload = {"event": event, **scrub(fields)}
    current = correlation_id.get()
    if current:
        payload["correlation_id"] = current
    print(json.dumps(payload, default=str), flush=True)
