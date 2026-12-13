from consumer import consume
from outbox import enqueue, publish_pending


def test_event_written_in_same_transaction(db):
    with db.begin():
        enqueue(db, "run-1", "run.created", {"run_id": "run-1"})
    assert db.execute("select count(*) from outbox").scalar() == 1


def test_duplicate_delivery_is_ignored(db):
    calls = []
    event = {"id": "e1", "type": "run.created", "payload": {}}
    assert consume(db, event, lambda e: calls.append(e)) is True
    assert consume(db, event, lambda e: calls.append(e)) is False
    assert len(calls) == 1


def test_publish_failure_keeps_row_unpublished(db):
    with db.begin():
        enqueue(db, "run-1", "run.created", {})

    def failing_publish(_):
        raise RuntimeError("redis down")

    assert publish_pending(db, failing_publish) == 0
    assert db.execute("select count(*) from outbox where published_at is null").scalar() == 1
