from db.session import engine
from sqlalchemy import inspect


def test_all_required_tables_exist():
    names = set(inspect(engine).get_table_names())
    assert {
        "projects", "users", "sessions", "authorized_targets", "runs",
        "run_transitions", "run_reports", "outbox", "outbox_consumed",
        "agent_executions", "journeys", "findings", "finding_evidence",
        "verification_attempts", "artifacts", "budget_reservations",
        "daily_spend", "adjudications", "benchmark_runs",
        "integration_links",
    } <= names


def test_findings_unique_fingerprint_per_run():
    insp = inspect(engine)
    uniques = [u["column_names"] for u in insp.get_unique_constraints("findings")]
    assert ["run_id", "fingerprint"] in uniques
