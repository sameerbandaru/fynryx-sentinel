import os
import subprocess
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:55432/sentinel_test",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("MINIO_ENDPOINT", "localhost:9000")
os.environ.setdefault("MINIO_ACCESS_KEY", "minio")
os.environ.setdefault("MINIO_SECRET_KEY", "minio123")

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = ROOT / "apps" / "demo-booking"
DEMO_PORT = 3011
DEMO_URL = f"http://localhost:{DEMO_PORT}"
VERIFIER_TOKEN = "test-token"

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
def seeded(db):
    from auth.passwords import hash_password

    db.execute(
        text(
            """insert into users (id, email, password_hash, role)
               values (gen_random_uuid(), 'a@fynryx.dev', :h, 'member')"""
        ),
        {"h": hash_password("secret")},
    )
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'default') returning id"
    )
    db.scalar(
        """insert into authorized_targets
           (id, project_id, url_pattern, mode, active, approved_by, approved_at)
           values (gen_random_uuid(), :p, :u, 'SAFE_TEST', true, 'test', now())
           returning id""",
        {"p": project_id, "u": DEMO_URL + "%"},
    )
    db.commit()
    return SimpleNamespace(project_id=project_id, target_url=DEMO_URL + "/checkout")


@pytest.fixture
def api_client(seeded):
    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app, base_url="https://testserver") as client:
        response = client.post(
            "/auth/login", json={"email": "a@fynryx.dev", "password": "secret"}
        )
        assert response.status_code == 200
        client.headers["x-csrf-token"] = response.json()["csrf_token"]
        yield client


def _demo_ready() -> bool:
    try:
        with urllib.request.urlopen(DEMO_URL + "/search", timeout=2) as response:
            return response.status == 200
    except Exception:
        return False


@pytest.fixture(scope="module")
def demo_server():
    env = dict(os.environ)
    env.update(
        {
            "DEMO_MODE": "defective",
            "NEXT_PUBLIC_DEMO_MODE": "defective",
            "VERIFIER_TOKEN": VERIFIER_TOKEN,
        }
    )
    proc = subprocess.Popen(
        ["node", "node_modules/next/dist/bin/next", "dev", "-p", str(DEMO_PORT)],
        cwd=str(DEMO_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    try:
        deadline = time.time() + 120
        while time.time() < deadline:
            if _demo_ready():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("demo server did not become ready")
        # Warm the routes so dev compilation does not race the engine timeouts.
        for route in ("/search", "/checkout"):
            urllib.request.urlopen(DEMO_URL + route, timeout=30).read()
        yield DEMO_URL
    finally:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                check=False,
            )
        else:
            proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
