from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_compose_defines_required_services():
    config = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    assert {
        "web",
        "api",
        "orchestrator",
        "agent",
        "browser",
        "proxy",
        "postgres",
        "redis",
        "minio",
        "demo-booking",
    } <= set(config["services"])


def test_no_anonymous_run_creation():
    config = (ROOT / "infrastructure" / "Caddyfile").read_text()
    assert "basicauth" in config or "forward_auth" in config
    # The login page and auth endpoints must remain reachable without a session.
    assert "not path /login /api/auth/login" in config


def test_browser_service_is_restricted():
    config = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    browser = config["services"]["browser"]
    assert browser["read_only"] is True
    assert browser["user"] != "0"
    # Only the CDP token is injected; no provider, database, or session secrets.
    assert set(browser["environment"]) == {"CDP_TOKEN"}


def test_browser_cannot_join_the_internal_network():
    config = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    browser = config["services"]["browser"]
    assert browser["networks"] == ["egress"]
    assert "internal" not in browser["networks"]
