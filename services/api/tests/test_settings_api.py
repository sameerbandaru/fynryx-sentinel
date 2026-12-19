def test_settings_requires_authentication(client):
    assert client.get("/settings").status_code == 401


def test_settings_returns_server_config_without_secrets(auth_client, monkeypatch):
    monkeypatch.setenv("RUN_BUDGET_UNITS", "300")
    monkeypatch.setenv("DAILY_BUDGET_UNITS", "4000")
    monkeypatch.setenv("MAX_CONCURRENT_RUNS", "3")
    monkeypatch.setenv("ARTIFACT_RETENTION_DAYS", "14")
    monkeypatch.setenv("INFERENCE_API_KEY", "super-secret-key")
    monkeypatch.setenv("INFERENCE_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("MODEL_EXPLORE", "model-explore")
    monkeypatch.setenv("MODEL_FUNCTIONAL", "model-functional")
    monkeypatch.setenv("MODEL_VERIFY", "model-verify")

    response = auth_client.get("/settings")
    assert response.status_code == 200
    body = response.json()
    assert body["budgets"]["run_limit_units"] == 300
    assert body["budgets"]["daily_limit_units"] == 4000
    assert body["budgets"]["max_concurrent_runs"] == 3
    assert body["retention_days"]["artifacts"] == 14
    assert body["inference"]["base_url"] == "https://provider.example/v1"
    assert body["inference"]["models"] == {
        "EXPLORER": "model-explore",
        "FUNCTIONAL": "model-functional",
        "VERIFIER": "model-verify",
    }
    assert body["inference"]["provider_configured"] is True
    assert "super-secret-key" not in response.text
