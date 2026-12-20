"""Synthetic business-rule oracles for booking and calendar boundaries.

These functions are deterministic and model-free. They encode the reviewed
rules used for the Livraah pilot fixtures without contacting any real service.
Amounts are integer paise.
"""

from datetime import UTC, date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
BOOKING_HORIZON_DAYS = 45
CANCELLATION_LOCK_DAYS = 7


def booking_amount_paise(monthly_rent_paise: int) -> int:
    if monthly_rent_paise < 0:
        raise ValueError("monthly rent cannot be negative")
    return monthly_rent_paise // 10


def check_in_reference_paise(monthly_rent_paise: int, deposit_paise: int) -> int:
    if deposit_paise < 0:
        raise ValueError("deposit cannot be negative")
    return (
        monthly_rent_paise
        + deposit_paise
        - booking_amount_paise(monthly_rent_paise)
    )


def booking_horizon_allowed(days_until_move_in: int) -> bool:
    return 0 <= days_until_move_in <= BOOKING_HORIZON_DAYS


def cancellation_allowed(days_until_move_in: int) -> bool:
    return days_until_move_in > CANCELLATION_LOCK_DAYS


def ist_today(utc_now: datetime) -> date:
    if utc_now.tzinfo is None:
        utc_now = utc_now.replace(tzinfo=UTC)
    return utc_now.astimezone(IST).date()


def days_until_move_in(today_ist: date, check_in: date) -> int:
    return (check_in - today_ist).days


def per_role_availability(role: str, beds: list[str], assignment: dict) -> dict:
    """Synthetic per-role view after one assignment."""
    assigned = assignment.get("bed_id")
    if assigned not in beds:
        raise ValueError("assignment references an unknown bed")
    vacant = [bed for bed in beds if bed != assigned]
    if role == "owner":
        return {
            "role": "owner",
            "visible_beds": list(beds),
            "occupied": [assigned],
            "vacant": vacant,
        }
    if role == "resident":
        return {
            "role": "resident",
            "my_bed": assigned,
            "my_bed_status": "occupied",
            "vacant": vacant,
        }
    raise ValueError(f"unsupported role: {role}")
