from sqlalchemy import text


def run_cleanup(db):
    db.execute(text("delete from artifacts where expires_at < now()"))
    db.execute(
        text("delete from runs where finished_at < now() - interval '90 days'")
    )
    db.execute(
        text(
            "delete from benchmark_runs where created_at < now() - interval '180 days'"
        )
    )
    db.execute(
        text(
            """delete from artifacts a
               where not exists (
                   select 1 from finding_evidence e where e.artifact_id = a.id
               )
               and a.created_at < now() - interval '1 day'"""
        )
    )
