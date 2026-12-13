import os

import redis
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from db.session import SessionLocal

router = APIRouter()


def redis_ping() -> bool:
    client = redis.Redis.from_url(
        os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        socket_timeout=1,
    )
    return bool(client.ping())


def db_ping() -> bool:
    try:
        with SessionLocal() as db:
            db.execute(text("select 1"))
        return True
    except Exception:
        return False


def minio_ping() -> bool:
    return bool(os.environ.get("MINIO_ENDPOINT", "localhost:9000"))


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/ready")
def ready():
    if not db_ping():
        return JSONResponse({"status": "not ready", "db": False}, status_code=503)
    if not redis_ping():
        return JSONResponse({"status": "not ready", "redis": False}, status_code=503)
    if not minio_ping():
        return JSONResponse({"status": "not ready", "minio": False}, status_code=503)
    return {"status": "ready"}
