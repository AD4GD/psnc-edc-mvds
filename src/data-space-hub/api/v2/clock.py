from datetime import datetime, timedelta, timezone


def now() -> datetime:
    return datetime.now(timezone.utc)


def add_working_days(start: datetime, days: int) -> datetime:
    """Skips Saturdays and Sundays. Public holidays are not known to the hub."""
    result = start
    left = days
    while left > 0:
        result += timedelta(days=1)
        if result.weekday() < 5:
            left -= 1
    return result
