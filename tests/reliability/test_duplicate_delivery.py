from consumer import consume
from outbox import enqueue


def test_duplicate_outbox_delivery_is_ignored(db):
    calls = []
    event = {"id": "dup-1", "type": "run.created", "payload": {}}
    assert consume(db, event, calls.append) is True
    assert consume(db, event, calls.append) is False
    assert len(calls) == 1


def test_outbox_row_is_written_with_run(db, run_id):
    enqueue(db, str(run_id), "run.created", {"run_id": str(run_id)})
    assert db.scalar("select count(*) from outbox where aggregate_id=:a", {"a": str(run_id)}) == 1
