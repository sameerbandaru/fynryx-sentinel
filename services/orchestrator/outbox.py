import json

from sqlalchemy import text


def enqueue(session, aggregate_id, event_type, payload):
    session.execute(
        text(
            """insert into outbox (id, aggregate_id, event_type, payload, attempts)
               values (gen_random_uuid(), :a, :t, cast(:p as jsonb), 0)"""
        ),
        {"a": aggregate_id, "t": event_type, "p": json.dumps(payload)},
    )


def publish_pending(session, publish, limit=100):
    rows = session.execute(
        text(
            """select id, event_type, payload from outbox
               where published_at is null order by id limit :n for update skip locked"""
        ),
        {"n": limit},
    ).fetchall()
    sent = 0
    for row in rows:
        try:
            publish({"id": str(row.id), "type": row.event_type, "payload": row.payload})
            session.execute(
                text("update outbox set published_at=now() where id=:i"),
                {"i": row.id},
            )
            sent += 1
        except Exception as exc:
            session.execute(
                text("update outbox set attempts=attempts+1, last_error=:e where id=:i"),
                {"e": str(exc), "i": row.id},
            )
    return sent
