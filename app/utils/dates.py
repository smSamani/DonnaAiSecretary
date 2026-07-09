from datetime import datetime, timezone, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

def parse_explicit_time(time_str: str) -> Optional[datetime]:
    if not time_str:
        return None
    normalized = time_str.strip().lower()
    if normalized.startswith("tomorrow at "):
        hour_text = normalized.removeprefix("tomorrow at ").strip()
        try:
            hour = int(hour_text.split(":", 1)[0])
        except ValueError:
            return None
        if not 0 <= hour <= 23:
            return None
        local_tz = ZoneInfo("Europe/London")
        tomorrow = datetime.now(local_tz).date() + timedelta(days=1)
        return datetime(
            tomorrow.year,
            tomorrow.month,
            tomorrow.day,
            hour,
            tzinfo=local_tz,
        )
    try:
        # Expected ISO format like 2026-07-07T10:00:00+00:00
        return datetime.fromisoformat(time_str)
    except ValueError:
        return None
