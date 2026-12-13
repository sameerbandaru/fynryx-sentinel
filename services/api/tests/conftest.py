import os

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:55432/sentinel_test",
)

import pytest
from sqlalchemy import create_engine, text

_SCHEMA_READY = False


@pytest.fixture
def client():
    global _SCHEMA_READY
    from db.models import Base
    from fastapi.testclient import TestClient

    engine = create_engine(os.environ["DATABASE_URL"])
    if not _SCHEMA_READY:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        _SCHEMA_READY = True
    with engine.begin() as conn:
        tables = ", ".join(Base.metadata.tables)
        conn.execute(text(f"truncate {tables} restart identity cascade"))
        from auth.passwords import hash_password

        conn.execute(
            text(
                """insert into users (id, email, password_hash, role)
                   values (gen_random_uuid(), 'a@fynryx.dev', :h, 'member')"""
            ),
            {"h": hash_password("secret")},
        )

    from main import app

    with TestClient(app, base_url="https://testserver") as c:
        yield c
    engine.dispose()
