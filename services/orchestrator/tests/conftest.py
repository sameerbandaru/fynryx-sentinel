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


@pytest.fixture
def db():
    from db.models import Base

    engine = create_engine(os.environ["DATABASE_URL"])
    Base.metadata.create_all(engine)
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
