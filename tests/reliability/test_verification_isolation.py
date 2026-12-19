"""Verification state isolation: fresh contexts per attempt, no reset token for discovery."""

import json

from browser.interface import ActionResult, PageState
from browser.playwright_context import PlaywrightContext
from fynryx_contracts import RunPolicySnapshot
from leases import claim
from verifier.worker import verify_finding


class _ReplayContext:
    def __init__(self, contexts):
        self._contexts = contexts
        self.resets = []
        self.actions = []
        self.closed = False
        self.current = None
        contexts.append(self)

    def open(self):
        return self

    def reset_state(self, seed):
        self.resets.append(seed)

    def act(self, action):
        self.actions.append(action.tool)
        return ActionResult(ok=True, action=action.model_dump(), state_hash="s")

    def observe(self):
        return PageState(url="http://demo-booking/checkout", dom={"total": "120.00"})

    def close(self):
        self.closed = True


class _ReplayEngine:
    def __init__(self):
        self.contexts = []

    def open_context(self, policy):
        return _ReplayContext(self.contexts)


class _Store:
    def get(self, key):
        return json.dumps(
            [
                {
                    "tool": "navigate",
                    "params": {"url": "http://demo-booking/checkout"},
                    "locator": {"strategy": "role_name", "role": "button", "name": "x"},
                    "preconditions": {},
                }
            ]
        ).encode()


class _Request:
    def __init__(self):
        self.posts = []

    def post(self, *args, **kwargs):
        self.posts.append((args, kwargs))


class _PageContext:
    def __init__(self):
        self.cleared = 0

    def clear_cookies(self):
        self.cleared += 1


class _Page:
    def __init__(self):
        self.request = _Request()
        self._context = _PageContext()
        self.url = "about:blank"

    def on(self, *args, **kwargs):
        pass

    def route(self, *args, **kwargs):
        pass

    @property
    def context(self):
        return self._context

    def evaluate(self, *args, **kwargs):
        return None

    def reload(self, *args, **kwargs):
        pass


def _policy():
    return RunPolicySnapshot(
        authorized_domains=["demo-booking"],
        mode="SAFE_TEST",
        budget={
            "approved_rules": [
                {
                    "id": "total-360",
                    "kind": "TEXT_CONTAINS",
                    "target": "#total",
                    "expected": "360.00",
                    "source": "tests/reliability/test_verification_isolation.py",
                    "version": "1",
                }
            ]
        },
        redaction_policy_version="v1",
        policy_epoch=1,
    )


def _seed(db, run_factory):
    run_id = run_factory(state="VERIFYING", budget_limit_units=1000)
    lease = claim(db, run_id, "worker-1")
    finding_id = db.scalar(
        """insert into findings
           (id, run_id, fingerprint, category, title, severity, confidence,
            verification_status, evidence_completeness, release_eligible,
            expected, actual, routes, elements, failure_signature, assertion)
           values (gen_random_uuid(), :r, 'fp', 'FUNCTIONAL', 'Total wrong',
                   'medium', 0.5, 'UNVERIFIED', 'INCOMPLETE', false,
                   'total is 360', 'total is 120', '["/checkout"]'::jsonb,
                   '["#total"]'::jsonb, 'sig', cast(:a as jsonb))
           returning id""",
        {
            "r": run_id,
            "a": json.dumps(
                {"kind": "TEXT_CONTAINS", "target": "#total", "expected": "360.00"}
            ),
        },
    )
    artifact_id = db.scalar(
        """insert into artifacts
           (id, run_id, kind, content_type, storage_key, sha256, size,
            redaction_status, policy_version)
           values (gen_random_uuid(), :r, 'trace', 'application/json',
                   'runs/trace.json', 'abc', 1, 'CLEAN', 'v1')
           returning id""",
        {"r": run_id},
    )
    db.execute(
        """insert into finding_evidence (finding_id, artifact_id, role)
           values (cast(:f as uuid), cast(:a as uuid), 'trace')""",
        {"f": finding_id, "a": artifact_id},
    )
    db.commit()
    return lease, finding_id


def test_each_attempt_uses_a_fresh_isolated_context(db, run_factory):
    lease, finding_id = _seed(db, run_factory)
    engine = _ReplayEngine()
    status = verify_finding(db, lease, finding_id, engine, _policy(), _Store())
    assert status.value == "CONFIRMED"

    assert len(engine.contexts) == 2
    first, second = engine.contexts
    assert first is not second
    assert first.resets == [1] and second.resets == [1]
    assert first.closed and second.closed

    attempts = db.execute(
        """select attempt_no, outcome from verification_attempts
           where finding_id=:f order by attempt_no""",
        {"f": finding_id},
    ).fetchall()
    assert [(a.attempt_no, a.outcome) for a in attempts] == [
        (1, "REPRODUCED"),
        (2, "REPRODUCED"),
    ]


def test_discovery_reset_is_not_possible_without_verifier_token():
    page = _Page()
    ctx = PlaywrightContext(
        page,
        _policy(),
        {},
        verifier_token=None,
        reset_url="http://demo-booking/__test__/reset",
    )
    ctx.reset_state(1)
    assert page.request.posts == []
    assert page.context.cleared == 1


def test_reset_request_carries_verifier_token_when_configured():
    page = _Page()
    ctx = PlaywrightContext(
        page,
        _policy(),
        {},
        verifier_token="verifier-secret",
        reset_url="http://demo-booking/__test__/reset",
    )
    ctx.reset_state(7)
    assert len(page.request.posts) == 1
    args, kwargs = page.request.posts[0]
    assert args[0] == "http://demo-booking/__test__/reset"
    assert kwargs["headers"] == {"x-verifier-token": "verifier-secret"}
    assert kwargs["data"] == {"seed": 7}
