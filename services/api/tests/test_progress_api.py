def _seed_run(db):
    project_id = db.scalar(
        "insert into projects (id, name) values (gen_random_uuid(), 'default') returning id"
    )
    run_id = db.scalar(
        """insert into runs
           (id, project_id, target_url, objective, state, policy_snapshot,
            budget_limit_units, budget_spent_units, budget_reserved_units)
           values (gen_random_uuid(), :p, 'http://demo-booking/search',
                   'find booking defects', 'RUNNING',
                   '{"mode": "SAFE_TEST"}'::jsonb, 200, 12, 5)
           returning id""",
        {"p": project_id},
    )
    db.execute(
        """insert into agent_executions (id, run_id, role, state, attempt_id, usage)
           values (gen_random_uuid(), :r, 'EXPLORER', 'COMPLETED',
                   gen_random_uuid(), '{}'::jsonb),
                  (gen_random_uuid(), :r, 'FUNCTIONAL', 'RUNNING',
                   gen_random_uuid(), '{}'::jsonb)""",
        {"r": run_id},
    )
    db.execute(
        """insert into journeys (id, run_id, discovered_by, steps, routes, status)
           values (gen_random_uuid(), :r, 'agent-1',
                   '[{"tool": "navigate", "params": {}, "locator": {"strategy": "css"}}]'::jsonb,
                   '["/search", "/results"]'::jsonb, 'DISCOVERED')""",
        {"r": run_id},
    )
    db.commit()
    return run_id


def test_progress_includes_run_metadata_agents_and_journeys(auth_client, db):
    run_id = _seed_run(db)
    response = auth_client.get(f"/runs/{run_id}/progress")
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "RUNNING"
    assert body["target_url"] == "http://demo-booking/search"
    assert body["objective"] == "find booking defects"
    assert body["mode"] == "SAFE_TEST"
    assert body["budget"] == {"limit_units": 200, "spent_units": 12, "reserved_units": 5}
    assert [agent["role"] for agent in body["agents"]] == ["EXPLORER", "FUNCTIONAL"]
    assert body["agents"][0]["state"] == "COMPLETED"
    assert body["agents"][0]["usage"] == {}
    assert body["journeys_count"] == 1
    assert body["journeys"][0]["status"] == "DISCOVERED"
    assert body["journeys"][0]["routes"] == ["/search", "/results"]
    assert body["journeys"][0]["step_count"] == 1
    assert body["candidates_count"] == 0
    assert body["confirmed_count"] == 0
