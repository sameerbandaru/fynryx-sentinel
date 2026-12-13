"""Idempotent provisioning for the private MVP.

Creates the default project, an invited user, and the authorized demo target.
"""

import os

from auth.passwords import hash_password
from db.session import SessionLocal
from sqlalchemy import text


def seed(
    db,
    email: str = "a@fynryx.dev",
    password: str = "secret",
    role: str = "member",
    project_name: str = "default",
    target_pattern: str = "http://demo-booking%",
    mode: str = "SAFE_TEST",
) -> dict:
    project_id = db.execute(
        text("select id from projects where name=:n order by created_at limit 1"),
        {"n": project_name},
    ).scalar()
    if project_id is None:
        project_id = db.execute(
            text(
                "insert into projects (id, name) values (gen_random_uuid(), :n) returning id"
            ),
            {"n": project_name},
        ).scalar()

    db.execute(
        text(
            """insert into users (id, email, password_hash, role)
               values (gen_random_uuid(), :e, :h, :r)
               on conflict (email) do nothing"""
        ),
        {"e": email, "h": hash_password(password), "r": role},
    )

    db.execute(
        text(
            """insert into authorized_targets
               (id, project_id, url_pattern, mode, active, approved_by, approved_at)
               values (gen_random_uuid(), :p, :u, :m, true, 'seed', now())
               on conflict (project_id, url_pattern) do nothing"""
        ),
        {"p": project_id, "u": target_pattern, "m": mode},
    )
    return {"project_id": str(project_id), "email": email, "target": target_pattern}


def main() -> None:
    with SessionLocal() as db:
        result = seed(db, password=os.environ.get("SEED_PASSWORD", "secret"))
        db.commit()
    print(result)


if __name__ == "__main__":
    main()
