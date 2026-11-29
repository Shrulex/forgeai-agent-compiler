"""Current date/time tool with explicit timezone selection."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def get_current_date(timezone_name: str = "UTC") -> dict[str, str]:
    """Return the current local datetime, ISO timestamp, and date."""

    try:
        zone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown timezone: {timezone_name}") from exc
    now = datetime.now(zone)
    return {
        "timezone": timezone_name,
        "date": now.date().isoformat(),
        "datetime": now.isoformat(),
        "utc_offset": now.strftime("%z"),
    }
