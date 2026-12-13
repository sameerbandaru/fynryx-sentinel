import os

import redis


def queue_ping() -> bool:
    try:
        client = redis.Redis.from_url(
            os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
            socket_timeout=1,
        )
        return bool(client.ping())
    except Exception:
        return False


def agent_ready() -> dict:
    queue_ok = queue_ping()
    return {"ready": queue_ok, "queue": queue_ok}
