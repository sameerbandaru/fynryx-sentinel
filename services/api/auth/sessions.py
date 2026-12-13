import hashlib
import secrets
from types import SimpleNamespace

from sqlalchemy import text


def _digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def create_session(db, user_id: str) -> str:
    raw = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    db.execute(
        text(
            """insert into sessions
               (id, user_id, token_hash, csrf_secret_hash, expires_at)
               values (gen_random_uuid(), :u, :t, :c, now() + interval '12 hours')"""
        ),
        {"u": user_id, "t": _digest(raw), "c": _digest(csrf)},
    )
    return raw


def load_session(db, raw_token: str | None):
    if not raw_token:
        return None
    row = db.execute(
        text(
            """select id, user_id from sessions
               where token_hash=:t and revoked_at is null
                 and expires_at > now()
                 and last_seen_at > now() - interval '30 minutes'"""
        ),
        {"t": _digest(raw_token)},
    ).first()
    if row is None:
        return None
    db.execute(
        text("update sessions set last_seen_at=now() where id=:i"),
        {"i": row.id},
    )
    return SimpleNamespace(id=row.id, user_id=row.user_id)


def revoke_session(db, raw_token: str | None) -> None:
    if not raw_token:
        return
    db.execute(
        text("update sessions set revoked_at=now() where token_hash=:t and revoked_at is null"),
        {"t": _digest(raw_token)},
    )
