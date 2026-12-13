import json
import re

from fynryx_contracts import RedactionStatus

SENSITIVE_KEYS = re.compile(
    r"(authorization|cookie|set-cookie|token|secret|password|api[-_]?key)", re.I
)
PII_PATTERNS = [
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    re.compile(r"\b4[0-9]{12}(?:[0-9]{3})?\b"),
]
TOKEN_VALUE = re.compile(r"(token=)[^\s&\"']+", re.I)
PASSWORD_VALUE = re.compile(r"((?:password|passwd|secret|api[-_]?key)=)[^\s&\"']+", re.I)
BEARER_VALUE = re.compile(r"(bearer\s+)\S+", re.I)
PASSWORD_INPUT = re.compile(
    r'(<input[^>]*type=["\']?password["\']?[^>]*value=["\'])([^"\']*)(["\'])', re.I
)
UNREDACTABLE = re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")


def _scrub_text(value: str) -> str:
    value = PASSWORD_INPUT.sub(r"\1[REDACTED]\3", value)
    value = TOKEN_VALUE.sub(r"\1[REDACTED]", value)
    value = PASSWORD_VALUE.sub(r"\1[REDACTED]", value)
    value = BEARER_VALUE.sub(r"\1[REDACTED]", value)
    for pattern in PII_PATTERNS:
        value = pattern.sub("[REDACTED]", value)
    return value


def redact_for_provider(payload):
    text = json.dumps(payload, default=str)
    if UNREDACTABLE.search(text):
        return None, RedactionStatus.WITHHELD

    redacted = False

    def walk(node):
        nonlocal redacted
        if isinstance(node, dict):
            result = {}
            for key, value in node.items():
                if SENSITIVE_KEYS.search(key):
                    result[key] = "[REDACTED]"
                    redacted = True
                else:
                    result[key] = walk(value)
            return result
        if isinstance(node, list):
            return [walk(item) for item in node]
        if isinstance(node, str):
            cleaned = _scrub_text(node)
            if cleaned != node:
                redacted = True
            return cleaned
        return node

    out = walk(payload)
    return out, (RedactionStatus.REDACTED if redacted else RedactionStatus.CLEAN)
