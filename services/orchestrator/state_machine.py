from fynryx_contracts import RunState as S

TERMINAL = frozenset({S.COMPLETED, S.FAILED, S.CANCELLED, S.TIMED_OUT, S.BUDGET_EXCEEDED})

_ALLOWED = {
    S.QUEUED: {S.RUNNING, S.CANCELLED, S.FAILED},
    S.RUNNING: {S.VERIFYING, S.CANCELLED, S.FAILED, S.TIMED_OUT, S.BUDGET_EXCEEDED},
    S.VERIFYING: {S.FINALIZING, S.CANCELLED, S.FAILED, S.TIMED_OUT, S.BUDGET_EXCEEDED},
    S.FINALIZING: {S.COMPLETED, S.FAILED},
}
ALLOWED = {k: frozenset(v) for k, v in _ALLOWED.items()}


def transition(current: S, target: S) -> S:
    if current in TERMINAL:
        raise ValueError(f"terminal state {current} is immutable")
    if target not in ALLOWED.get(current, frozenset()):
        raise ValueError(f"illegal transition {current} -> {target}")
    return target


def assert_terminal(state: S) -> None:
    if state not in TERMINAL:
        raise ValueError(f"{state} is not terminal")
