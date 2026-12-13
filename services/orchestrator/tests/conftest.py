import os

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:55432/sentinel_test",
)

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker


class TextSession:
    """Session proxy that accepts raw SQL strings in tests."""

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

    def rollback(self):
        return self._session.rollback()

    def close(self):
        return self._session.close()

    def __getattr__(self, name):
        return getattr(self._session, name)


_SCHEMA_READY = False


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
def project_id(db):
    return db.scalar("insert into projects (id, name) values (gen_random_uuid(), 'test') returning id")


@pytest.fixture
def run_factory(db, project_id):
    def make(state="QUEUED", budget_limit_units=100000):
        return db.scalar(
            """insert into runs
               (id, project_id, target_url, objective, state, policy_snapshot, budget_limit_units)
               values (gen_random_uuid(), :p, 'http://demo-booking', 'test', :s,
                       '{}'::jsonb, :b)
               returning id""",
            {"p": project_id, "s": state, "b": budget_limit_units},
        )

    return make


@pytest.fixture
def run_id(run_factory):
    return run_factory()


@pytest.fixture
def daily_spend(db):
    db.execute(
        """insert into daily_spend (spend_date, spent_units, reserved_units, limit_units)
           values (current_date, 0, 0, 2000)
           on conflict (spend_date) do update set spent_units=0, reserved_units=0, limit_units=2000"""
    )
    return db
