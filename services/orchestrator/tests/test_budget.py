import pytest

from budget import BudgetExceeded, mark_uncertain, reserve, settle


def test_reservation_counts_against_run_and_daily(db, run_id, daily_spend):
    r = reserve(db, run_id, "inference", 100)
    assert r.state == "RESERVED"
    settle(db, r, 80)
    assert db.execute("select spent_units from daily_spend where spend_date=current_date").scalar() == 80


def test_daily_limit_is_atomic(db, run_factory, daily_spend):
    first = run_factory()
    second = run_factory()
    reserve(db, first, "inference", 1500)
    with pytest.raises(BudgetExceeded):
        reserve(db, second, "inference", 600)  # 1500 + 600 > 2000


def test_uncertain_keeps_counting(db, run_id, daily_spend):
    r = reserve(db, run_id, "inference", 100)
    mark_uncertain(db, r)
    assert (
        db.execute("select reserved_units from daily_spend where spend_date=current_date").scalar()
        >= 100
    )
