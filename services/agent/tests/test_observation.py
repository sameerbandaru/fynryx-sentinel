import json

from runtime.observation import build_observation


def test_observation_never_contains_raw_password_field():
    obs = build_observation(
        {"dom": '<input type="password" value="hunter2">'},
        budget=1000,
    )
    assert "hunter2" not in json.dumps(obs.model_dump())
