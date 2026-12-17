import os
from dataclasses import dataclass

from sqlalchemy import text


@dataclass(frozen=True)
class Reservation:
    id: str
    run_id: str
    kind: str
    state: str
    estimated: int


class BudgetExceeded(RuntimeError):
    pass


def reserve(session, run_id, kind, max_cost_units):
    session.execute(
        text(
            """insert into daily_spend (spend_date, spent_units, reserved_units, limit_units)
               values (current_date, 0, 0, :limit)
               on conflict (spend_date) do nothing"""
        ),
        {"limit": int(os.environ.get("DAILY_BUDGET_UNITS", "2000"))},
    )
    spend = session.execute(
        text(
            """
            update daily_spend set reserved_units = reserved_units + :c
            where spend_date = current_date and spent_units + reserved_units + :c <= limit_units
            returning reserved_units
            """
        ),
        {"c": max_cost_units},
    ).first()
    if spend is None:
        raise BudgetExceeded("daily inference limit reached")
    run = session.execute(
        text(
            """
            update runs set budget_reserved_units = budget_reserved_units + :c
            where id=:id and budget_spent_units + budget_reserved_units + :c <= budget_limit_units
            returning id
            """
        ),
        {"c": max_cost_units, "id": run_id},
    ).first()
    if run is None:
        session.execute(
            text(
                "update daily_spend set reserved_units=reserved_units-:c where spend_date=current_date"
            ),
            {"c": max_cost_units},
        )
        raise BudgetExceeded("run inference budget reached")
    row = session.execute(
        text(
            """
            insert into budget_reservations (id, run_id, kind, state, estimated, expires_at)
            values (gen_random_uuid(), :id, :k, 'RESERVED', :c, now() + interval '10 minutes')
            returning id, run_id, kind, state, estimated
            """
        ),
        {"id": run_id, "k": kind, "c": max_cost_units},
    ).first()
    return Reservation(*row)


def settle(session, reservation, actual_units):
    session.execute(
        text("update budget_reservations set state='SETTLED', actual=:a where id=:id"),
        {"a": actual_units, "id": reservation.id},
    )
    session.execute(
        text(
            """update daily_spend
               set reserved_units=reserved_units-:e, spent_units=spent_units+:a
               where spend_date=current_date"""
        ),
        {"e": reservation.estimated, "a": actual_units},
    )
    session.execute(
        text(
            """update runs
               set budget_reserved_units=budget_reserved_units-:e,
                   budget_spent_units=budget_spent_units+:a
               where id=:id"""
        ),
        {"e": reservation.estimated, "a": actual_units, "id": reservation.run_id},
    )


def mark_uncertain(session, reservation):
    session.execute(
        text(
            "update budget_reservations set state='UNCERTAIN', expires_at=now() + interval '1 hour' where id=:id"
        ),
        {"id": reservation.id},
    )


def release(session, reservation):
    session.execute(
        text("update budget_reservations set state='RELEASED' where id=:id"),
        {"id": reservation.id},
    )
    session.execute(
        text(
            "update daily_spend set reserved_units=reserved_units-:e where spend_date=current_date"
        ),
        {"e": reservation.estimated},
    )
    session.execute(
        text(
            "update runs set budget_reserved_units=budget_reserved_units-:e where id=:id"
        ),
        {"e": reservation.estimated, "id": reservation.run_id},
    )
