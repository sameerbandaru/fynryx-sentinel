from datetime import UTC, date, datetime

import pytest
from verifier.business_rules import (
    booking_amount_paise,
    booking_horizon_allowed,
    cancellation_allowed,
    check_in_reference_paise,
    days_until_move_in,
    ist_today,
    per_role_availability,
)


def test_deposit_changes_leave_booking_principal_unchanged():
    rent = 850000  # Rs 8,500 in paise
    assert booking_amount_paise(rent) == 85000  # Rs 850
    assert check_in_reference_paise(rent, 1700000) == 2465000  # Rs 24,650
    assert check_in_reference_paise(rent, 500000) == 1265000
    assert booking_amount_paise(rent) == 85000  # unchanged by deposit


def test_booking_horizon_and_cancellation_boundaries():
    assert booking_horizon_allowed(45) is True
    assert booking_horizon_allowed(46) is False
    assert booking_horizon_allowed(0) is True
    assert booking_horizon_allowed(-1) is False
    assert cancellation_allowed(8) is True
    assert cancellation_allowed(7) is False
    assert cancellation_allowed(3) is False


def test_ist_calendar_boundary():
    utc = datetime(2026, 12, 20, 18, 45, tzinfo=UTC)
    assert utc.date() == date(2026, 12, 20)
    assert ist_today(utc) == date(2026, 12, 21)
    assert days_until_move_in(date(2026, 12, 21), date(2027, 2, 4)) == 45


def test_per_role_availability_after_simulated_assignment():
    beds = ["bed-a", "bed-b", "bed-c"]
    assignment = {"bed_id": "bed-a", "resident_id": "resident-1"}
    owner = per_role_availability("owner", beds, assignment)
    resident = per_role_availability("resident", beds, assignment)
    assert owner["occupied"] == ["bed-a"]
    assert owner["vacant"] == ["bed-b", "bed-c"]
    assert resident["my_bed"] == "bed-a"
    assert resident["my_bed_status"] == "occupied"
    assert resident["vacant"] == ["bed-b", "bed-c"]
    with pytest.raises(ValueError):
        per_role_availability("guest", beds, assignment)
