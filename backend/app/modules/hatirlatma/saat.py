from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

ISTANBUL = ZoneInfo("Europe/Istanbul")


def bugun() -> date:
    return datetime.now(ISTANBUL).date()
