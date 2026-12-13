import json

import leases
import outbox
import sentinel_runtime.leases as shared_leases
import sentinel_runtime.outbox as shared_outbox
from sentinel_runtime.logging import log_event


def test_orchestrator_outbox_is_the_shared_implementation():
    assert outbox.enqueue is shared_outbox.enqueue
    assert outbox.publish_pending is shared_outbox.publish_pending


def test_agent_leases_are_the_shared_implementation():
    assert leases.claim is shared_leases.claim
    assert leases.guarded_write is shared_leases.guarded_write


def test_structured_logging_scrubs_secrets(capsys):
    log_event(
        "test.event",
        run_id="r1",
        authorization="Bearer super-secret",
        password="hunter2",
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["event"] == "test.event"
    assert payload["run_id"] == "r1"
    assert payload["authorization"] == "[REDACTED]"
    assert payload["password"] == "[REDACTED]"
    assert "super-secret" not in json.dumps(payload)
    assert "hunter2" not in json.dumps(payload)
