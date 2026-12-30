from datetime import datetime, timezone


def iso(value: datetime) -> str:
    """XML Schema dateTime in UTC, to the second, as the credential examples write it."""
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
