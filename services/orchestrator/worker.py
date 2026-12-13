import time

from db.session import SessionLocal
from sentinel_runtime.outbox import publish_pending


def publish(event):
    print({"event": event["type"], "aggregate": event["payload"].get("run_id")}, flush=True)


def main() -> None:
    while True:
        with SessionLocal() as db:
            publish_pending(db, publish)
            db.commit()
        time.sleep(1)


if __name__ == "__main__":
    main()
