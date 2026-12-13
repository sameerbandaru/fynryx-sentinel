import json
import os
from types import SimpleNamespace

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:55432/sentinel_test",
)

import pytest
from browser.interface import PageState
from fynryx_contracts import (
    AgentAction,
    ExecutionMode,
    FindingCandidate,
    FindingCategory,
    InferenceRequest,
    InferenceResponse,
    InferenceUsage,
    JourneyTrace,
    ObservableAssertion,
    RunPolicySnapshot,
    VerificationStatus,
)
from sqlalchemy import create_engine
from sqlalchemy import text as sql_text
from sqlalchemy.orm import sessionmaker


def policy_snapshot():
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def click(ref):
    return AgentAction(tool="click", params={"ref": ref})


def action(tool, **params):
    assertion = params.pop("assertion", None)
    return AgentAction(tool=tool, params=params, assertion=assertion)


def snapshot(route=None):
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={"read_only_routes": ["/search", "/results"], "route": route},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def read_only():
    return ObservableAssertion(kind="TEXT_CONTAINS", target="#x", expected="y")


def policy(allow=None):
    return RunPolicySnapshot(
        authorized_domains=allow or ["allowed.example", "rebind.example"],
        mode="OBSERVE",
        budget={},
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def req(with_image=False, max_output_tokens=100):
    return InferenceRequest(
        messages=[{"role": "user", "content": "hi"}],
        model="fake",
        max_output_tokens=max_output_tokens,
        images=["data:image/png;base64,AAAA"] if with_image else [],
    )


class BudgetSpy:
    def __init__(self):
        self.reserved = 0

    def reserve(self):
        self.reserved += 1


@pytest.fixture
def budget_spy():
    return BudgetSpy()


@pytest.fixture
def fake_provider(budget_spy):
    from inference.fake import FakeProvider

    provider = FakeProvider()
    provider.budget_spy = budget_spy
    return provider


class ScriptedProvider:
    def __init__(self):
        self._tool = "snapshot"
        self._params = {}

    def always(self, tool, **params):
        self._tool = tool
        self._params = params

    def complete(self, prompt):
        return InferenceResponse(
            content="",
            tool_calls=[
                {
                    "function": {
                        "name": self._tool,
                        "arguments": json.dumps(self._params),
                    }
                }
            ],
            usage=InferenceUsage(input_tokens=1, output_tokens=1),
        )


class FakeLimits:
    max_actions = 100
    max_depth = 10


class FakeBudget:
    def reserve_for_next_call(self):
        return True


class FakeCtx:
    def __init__(self):
        self.limits = FakeLimits()
        self.provider = ScriptedProvider()
        self.executed_actions = 0
        self.cancel_after = None
        self.budget = FakeBudget()
        self.mode = ExecutionMode.SAFE_TEST
        self.policy = snapshot()
        self.tools = []

    def cancelled(self):
        return self.cancel_after is not None and self.executed_actions >= self.cancel_after

    def observe(self):
        return PageState(url="/search", dom={"page": "search"})

    def prompt(self, obs, tools):
        return None

    def execute(self, action):
        self.executed_actions += 1

    def observe_denial(self, reason):
        pass


@pytest.fixture
def fake_ctx():
    return FakeCtx()


def _artifact(status="CLEAN"):
    return SimpleNamespace(redaction_status=status)


def _complete_evidence():
    return {
        "screenshot": _artifact(),
        "trace": _artifact(),
        "action_log": _artifact(),
        "verification_attempts": _artifact(),
    }


@pytest.fixture
def confirmed_finding():
    return SimpleNamespace(
        evidence=_complete_evidence(),
        verification_status=VerificationStatus.CONFIRMED,
        evidence_completeness=None,
        release_eligible=False,
    )


@pytest.fixture
def withheld():
    return _artifact("WITHHELD")


@pytest.fixture
def findings():
    complete = SimpleNamespace(
        evidence=_complete_evidence(),
        verification_status=VerificationStatus.CONFIRMED,
    )
    incomplete = SimpleNamespace(
        evidence={**_complete_evidence(), "screenshot": None},
        verification_status=VerificationStatus.CONFIRMED,
    )
    return [complete, incomplete]


class FakeLocator:
    def __init__(self, matches=True, attrs=None):
        self._count = 1 if matches else 0
        self._attrs = attrs or {}

    def count(self):
        return self._count

    def get_attribute(self, name):
        return self._attrs.get(name)


class FakePage:
    def __init__(self):
        self.present = {"Book", "Search"}
        self.pages = {"/checkout": {"total": "0.00"}}
        self.current = "/checkout"

    def goto(self, path):
        if path not in self.pages:
            raise LookupError(path)
        self.current = path

    def text(self, selector):
        return self.pages[self.current].get(selector.lstrip("#"))

    def get_by_role(self, role, name=None, exact=False):
        return FakeLocator(name in self.present)

    def get_by_test_id(self, test_id):
        return FakeLocator(test_id in self.present)

    def locator(self, css):
        return FakeLocator(True, {"data-fp": "x"})

    def has_element(self, name):
        return name in self.present


@pytest.fixture
def page():
    return FakePage()


def trace_to(page, path):
    from fynryx_contracts import ActionStep, JourneyTrace

    return JourneyTrace(
        steps=[
            ActionStep(
                tool="navigate",
                params={"path": path},
                locator={"strategy": "role_name", "role": "button", "name": "x"},
                preconditions={"url_pattern": path},
            )
        ],
        routes=[path],
    )


def assertion(target, expected):
    return ObservableAssertion(kind="TEXT_CONTAINS", target=target, expected=expected)


def step_with_precondition(name):
    from fynryx_contracts import ActionStep

    return ActionStep(
        tool="click",
        params={"ref": name},
        locator={"strategy": "role_name", "role": "button", "name": "Missing"},
        preconditions={"url_pattern": "/search", "element_present": name},
    )


def trace(route):
    return JourneyTrace(steps=[], routes=[route])


def candidate(route, target, expected, actual):
    return FindingCandidate(
        category=FindingCategory.FUNCTIONAL,
        title=f"{target} is wrong",
        expected=expected,
        actual=actual,
        assertion=ObservableAssertion(kind="TEXT_CONTAINS", target=target, expected=expected),
        trace=[],
        routes=[route],
        failure_signature=f"{target}:{expected}:{actual}",
    )


class TextSession:
    def __init__(self, session):
        self._session = session

    def execute(self, statement, params=None):
        if isinstance(statement, str):
            statement = sql_text(statement)
        return self._session.execute(statement, params or {})

    def scalar(self, statement, params=None):
        return self.execute(statement, params).scalar()

    def commit(self):
        return self._session.commit()

    def __getattr__(self, name):
        return getattr(self._session, name)


_SCHEMA_READY = False


@pytest.fixture
def db():
    global _SCHEMA_READY
    from db.models import Base

    engine = create_engine(os.environ["DATABASE_URL"])
    if not _SCHEMA_READY:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        _SCHEMA_READY = True
    with engine.begin() as conn:
        tables = ", ".join(Base.metadata.tables)
        conn.execute(sql_text(f"truncate {tables} restart identity cascade"))
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    wrapped = TextSession(session)
    try:
        yield wrapped
        session.commit()
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def lease(db):
    from leases import claim

    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'agent') returning id"
    )
    run_id = db.scalar(
        """insert into runs (id, project_id, target_url, objective, state, policy_snapshot)
           values (gen_random_uuid(), :p, 'http://demo-booking', 'test', 'RUNNING', '{}'::jsonb)
           returning id""",
        {"p": project_id},
    )
    db.commit()
    return claim(db, run_id, "worker-1")
