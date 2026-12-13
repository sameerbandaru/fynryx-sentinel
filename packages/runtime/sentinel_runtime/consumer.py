from sqlalchemy import text


def consume(session, event, handler):
    inserted = session.execute(
        text(
            """insert into outbox_consumed (event_id) values (:id)
               on conflict do nothing returning event_id"""
        ),
        {"id": event["id"]},
    ).first()
    if inserted is None:
        return False
    handler(event)
    return True
