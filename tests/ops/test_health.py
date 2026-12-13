import pytest


@pytest.fixture
def stop_redis(monkeypatch):
    monkeypatch.setattr("routes.health.redis_ping", lambda: False)


def test_ready_fails_when_redis_down(client, stop_redis):
    assert client.get("/ready").status_code == 503
