import json

from sqlalchemy import text


def generate_report(db, run_id, version, snapshot):
    """Idempotent: re-delivery returns the existing report, never a duplicate."""
    existing = db.execute(
        text(
            """select id, status from run_reports
               where run_id=:r and version=:v"""
        ),
        {"r": run_id, "v": version},
    ).first()
    if existing is not None:
        return existing

    return db.execute(
        text(
            """insert into run_reports (id, run_id, version, status, snapshot, generated_at)
               values (gen_random_uuid(), :r, :v, 'generated', cast(:s as jsonb), now())
               on conflict (run_id, version) do nothing
               returning id, status"""
        ),
        {"r": run_id, "v": version, "s": json.dumps(snapshot)},
    ).first()
