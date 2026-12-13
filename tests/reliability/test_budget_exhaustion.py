import pytest

from budget import BudgetExceeded, reserve


def test_daily_limit_rejects_the_breaching_transaction(db, run_factory, daily_spend):
    first = run_factory()
    second = run_factory()
    reserve(db, first, "inference", 1500)
    with pytest.raises(BudgetExceeded):
        reserve(db, second, "inference", 600)


def test_run_budget_is_enforced(db, run_factory, daily_spend):
    run = run_factory(budget_limit_units=100)
    with pytest.raises(BudgetExceeded):
        reserve(db, run, "inference", 101)
