import os
from types import SimpleNamespace

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:55432/sentinel_test",
)

import pytest
from sqlalchemy import create_engine, text

_SCHEMA_READY = False


class TextSession:
    def __init__(self, session):
        self._session = session

    def execute(self, statement, params=None):
        if isinstance(statement, str):
            statement = text(statement)
        return self._session.execute(statement, params or {})

    def scalar(self, statement, params=None):
        return self.execute(statement, params).scalar()

    def begin(self):
        return self._session.begin()

    def commit(self):
        return self._session.commit()

    def close(self):
        return self._session.close()

    def __getattr__(self, name):
        return getattr(self._session, name)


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


@pytest.fixture
def db(client):
    from db.session import SessionLocal

    session = SessionLocal()
    wrapped = TextSession(session)
    try:
        yield wrapped
    finally:
        session.commit()
        session.close()


@pytest.fixture
def auth_client(client):
    r = client.post("/auth/login", json={"email": "a@fynryx.dev", "password": "secret"})
    assert r.status_code == 200
    client.headers["x-csrf-token"] = r.json()["csrf_token"]
    return client


@pytest.fixture
def seeded_target(client, db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'default') returning id"
    )
    target_id = db.scalar(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at)
           values (gen_random_uuid(), :p, 'http://demo-booking%', 'SAFE_TEST', true,
                   'test', now())
           returning id""",
        {"p": project_id},
    )
    db.commit()
    return SimpleNamespace(id=target_id, url="http://demo-booking/search")


@pytest.fixture
def expired_target(client, db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'default') returning id"
    )
    db.scalar(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at, expires_at)
           values (gen_random_uuid(), :p, 'http://expired.example%', 'OBSERVE', true,
                   'test', now(), now() - interval '1 day')
           returning id""",
        {"p": project_id},
    )
    db.commit()
    return SimpleNamespace(url="http://expired.example/x")
