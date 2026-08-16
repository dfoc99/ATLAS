"""Convert relative freshness windows into absolute datetime bounds."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple


_RELATIVE_RE = re.compile(
    r"^(?P<value>\d+)\s*(?P<unit>d|w|m|y|h|day|days|week|weeks|month|months|year|years|hour|hours)$",
    re.IGNORECASE,
)


def parse_freshness_window(
    window: str,
    now: Optional[datetime] = None,
) -> Tuple[Optional[datetime], Optional[datetime]]:
    """
    Parse a freshness_window string into (published_after, published_before).

    Supported forms:
    - Relative: "30d", "1y", "6m", "2w", "12h"
    - Absolute start: "2024-01-01"
    - Range: "2024-01-01:2025-01-01"
    - Empty / "all" / "any" → (None, None)
    """
    if not window or window.strip().lower() in {"", "all", "any", "none"}:
        return None, None

    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    text = window.strip()

    # Absolute range
    if ":" in text and not text.startswith("http"):
        parts = text.split(":", 1)
        after = _parse_date(parts[0].strip())
        before = _parse_date(parts[1].strip()) if parts[1].strip() else None
        return after, before

    # Absolute single date → treat as published_after
    if re.match(r"^\d{4}-\d{2}-\d{2}", text):
        return _parse_date(text), None

    # Relative
    m = _RELATIVE_RE.match(text)
    if not m:
        # Fallback: treat unknown as "no filter"
        return None, None

    value = int(m.group("value"))
    unit = m.group("unit").lower()

    if unit in {"h", "hour", "hours"}:
        delta = timedelta(hours=value)
    elif unit in {"d", "day", "days"}:
        delta = timedelta(days=value)
    elif unit in {"w", "week", "weeks"}:
        delta = timedelta(weeks=value)
    elif unit in {"m", "month", "months"}:
        delta = timedelta(days=value * 30)  # approximate
    elif unit in {"y", "year", "years"}:
        delta = timedelta(days=value * 365)  # approximate
    else:
        return None, None

    return now - delta, None


def _parse_date(s: str) -> Optional[datetime]:
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None