from preflight import is_blocked, run_preflight


def test_preflight_reports_required_fields(monkeypatch):
    monkeypatch.setattr("preflight.disk_free_gb", lambda: 50.0)
    monkeypatch.setattr("preflight.docker_available", lambda: True)
    report = run_preflight()
    for field in (
        "disk_free_gb",
        "docker_available",
        "ram_gb",
        "cpu_count",
        "ports",
        "dependencies",
        "blocked",
    ):
        assert field in report


def test_preflight_blocks_below_fifteen_gb(monkeypatch):
    monkeypatch.setattr("preflight.disk_free_gb", lambda: 14.9)
    report = run_preflight()
    assert report["blocked"] is True
    assert is_blocked(report) is True


def test_preflight_passes_with_sufficient_space(monkeypatch):
    monkeypatch.setattr("preflight.disk_free_gb", lambda: 40.0)
    monkeypatch.setattr("preflight.docker_available", lambda: True)
    report = run_preflight()
    assert is_blocked(report) is False
