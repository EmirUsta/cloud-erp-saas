from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

ISTANBUL = ZoneInfo("Europe/Istanbul")


def simdi_istanbul() -> datetime:
    return datetime.now(ISTANBUL)


def bugun_istanbul() -> date:
    return simdi_istanbul().date()
