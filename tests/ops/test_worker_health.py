import agent_health
import orchestrator_health


def test_orchestrator_ready_requires_db_and_queue(monkeypatch):
    monkeypatch.setattr(orchestrator_health, "db_ping", lambda: True)
    monkeypatch.setattr(orchestrator_health, "queue_ping", lambda: True)
    assert orchestrator_health.orchestrator_ready()["ready"] is True
    monkeypatch.setattr(orchestrator_health, "db_ping", lambda: False)
    assert orchestrator_health.orchestrator_ready()["ready"] is False


def test_agent_ready_requires_queue(monkeypatch):
    monkeypatch.setattr(agent_health, "queue_ping", lambda: True)
    assert agent_health.agent_ready()["ready"] is True
    monkeypatch.setattr(agent_health, "queue_ping", lambda: False)
    assert agent_health.agent_ready()["ready"] is False
