import pytest

from fynryx_contracts import RunState
from state_machine import TERMINAL, transition


def test_happy_path():
    s = RunState.QUEUED
    for nxt in [RunState.RUNNING, RunState.VERIFYING, RunState.FINALIZING, RunState.COMPLETED]:
        s = transition(s, nxt)
    assert s is RunState.COMPLETED


def test_terminal_states_are_immutable():
    for t in TERMINAL:
        with pytest.raises(ValueError):
            transition(t, RunState.RUNNING)


def test_cannot_complete_after_cancel():
    with pytest.raises(ValueError):
        transition(RunState.CANCELLED, RunState.COMPLETED)


def test_budget_exceeded_is_terminal():
    assert RunState.BUDGET_EXCEEDED in TERMINAL
