"""São Paulo time in one place. Business days skip weekends only (holidays are ignored)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

SAO_PAULO = ZoneInfo("America/Sao_Paulo")


def now() -> datetime:
    """Current aware time in America/Sao_Paulo."""
    return datetime.now(SAO_PAULO)


def _local(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError("an aware datetime is required")
    return moment.astimezone(SAO_PAULO)


def today(moment: datetime) -> date:
    return _local(moment).date()


def yesterday(moment: datetime) -> date:
    return today(moment) - timedelta(days=1)


def tomorrow(moment: datetime) -> date:
    return today(moment) + timedelta(days=1)


def is_business_day(d: date) -> bool:
    return d.weekday() < 5


def add_business_days(d: date, n: int) -> date:
    """Add `n` business days (Mon–Fri). n == 0 rolls a weekend date forward to Monday."""
    if n < 0:
        raise ValueError("n must be >= 0")
    current = d
    if n == 0:
        while not is_business_day(current):
            current += timedelta(days=1)
        return current
    added = 0
    while added < n:
        current += timedelta(days=1)
        if is_business_day(current):
            added += 1
    return current
