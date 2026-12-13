import os

import redis
from db.session import SessionLocal
from sqlalchemy import text


def db_ping() -> bool:
    try:
        with SessionLocal() as db:
            db.execute(text("select 1"))
        return True
    except Exception:
        return False


def queue_ping() -> bool:
    try:
        client = redis.Redis.from_url(
            os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
            socket_timeout=1,
        )
        return bool(client.ping())
    except Exception:
        return False


def orchestrator_ready() -> dict:
    db_ok = db_ping()
    queue_ok = queue_ping()
    return {"ready": db_ok and queue_ok, "db": db_ok, "queue": queue_ok}
