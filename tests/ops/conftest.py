import os
from types import SimpleNamespace

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:55432/sentinel_test",
)

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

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

    def commit(self):
        return self._session.commit()

    def __getattr__(self, name):
        return getattr(self._session, name)


@pytest.fixture
def db():
    global _SCHEMA_READY
    from db.models import Base

    engine = create_engine(os.environ["DATABASE_URL"])
    if not _SCHEMA_READY:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        _SCHEMA_READY = True
    with engine.begin() as conn:
        tables = ", ".join(Base.metadata.tables)
        conn.execute(text(f"truncate {tables} restart identity cascade"))
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    wrapped = TextSession(session)
    try:
        yield wrapped
        session.commit()
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app, base_url="https://testserver") as test_client:
        yield test_client


@pytest.fixture
def artifact_factory(db):
    def make(created_at=None):
        project_id = db.scalar(
            "insert into projects (id, name) values (gen_random_uuid(), 'ops') returning id"
        )
        run_id = db.scalar(
            """insert into runs (id, project_id, target_url, objective, state, policy_snapshot)
               values (gen_random_uuid(), :p, 'http://demo-booking', 'test', 'QUEUED', '{}'::jsonb)
               returning id""",
            {"p": project_id},
        )
        artifact_id = db.scalar(
            """insert into artifacts
               (id, run_id, kind, content_type, storage_key, sha256, size,
                redaction_status, policy_version, expires_at)
               values (gen_random_uuid(), :r, 'screenshot', 'image/png',
                       gen_random_uuid()::text, 'abc', 1, 'CLEAN', 'v1',
                       now() - interval '31 days')
               returning id""",
            {"r": run_id},
        )
        db.commit()
        return SimpleNamespace(id=artifact_id)

    return make


@pytest.fixture
def benchmark_result(db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'ops') returning id"
    )
    run_id = db.scalar(
        """insert into runs (id, project_id, target_url, objective, state, policy_snapshot)
           values (gen_random_uuid(), :p, 'http://demo-booking', 'test', 'COMPLETED', '{}'::jsonb)
           returning id""",
        {"p": project_id},
    )
    benchmark_id = db.scalar(
        """insert into benchmark_runs (id, run_id, environment, config, result)
           values (gen_random_uuid(), :r, 'defective', '{}'::jsonb,
                   '{"discovery_rate": 0.6}'::jsonb)
           returning id""",
        {"r": run_id},
    )
    db.commit()

    class Result:
        id = benchmark_id

        def reload(self):
            row = db.execute(
                "select result from benchmark_runs where id=:i", {"i": benchmark_id}
            ).first()
            return SimpleNamespace(metrics=row.result)

    return Result()
