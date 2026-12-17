"""Verification dispatch: enqueue each candidate exactly once."""

from sqlalchemy import text


def enqueue_verification(db, enqueue_job, run_id) -> int:
    rows = db.execute(
        text(
            """select f.id from findings f
               where f.run_id=:r
                 and not exists (
                   select 1 from verification_attempts v where v.finding_id=f.id
                 )"""
        ),
        {"r": run_id},
    ).fetchall()
    count = 0
    for row in rows:
        enqueue_job(
            {
                "run_id": str(run_id),
                "role": "VERIFIER",
                "attempt_id": "",
                "kind": "VERIFY",
                "payload": {"finding_id": str(row.id)},
            }
        )
        count += 1
    return count
