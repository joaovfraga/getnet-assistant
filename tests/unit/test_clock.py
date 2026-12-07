from datetime import UTC, date, datetime

import pytest

from getnet_assistant.clock import SAO_PAULO, add_business_days, today, tomorrow, yesterday


def test_utc_midnight_is_still_previous_day_in_sao_paulo():
    # 2026-12-07 01:30 UTC is 2026-12-06 22:30 in São Paulo (UTC-3).
    moment = datetime(2026, 12, 7, 1, 30, tzinfo=UTC)
    assert today(moment) == date(2026, 12, 6)
    assert yesterday(moment) == date(2026, 12, 5)
    assert tomorrow(moment) == date(2026, 12, 7)


def test_frozen_clock_dates():
    moment = datetime(2026, 12, 7, 10, 0, tzinfo=SAO_PAULO)
    assert yesterday(moment) == date(2026, 12, 6)
    assert tomorrow(moment) == date(2026, 12, 8)


def test_naive_datetime_rejected():
    with pytest.raises(ValueError):
        today(datetime(2026, 12, 7, 10, 0))


def test_business_days_monday_to_friday():
    monday = date(2026, 12, 7)
    assert add_business_days(monday, 4) == date(2026, 12, 11)


def test_friday_plus_one_business_day_is_monday():
    friday = date(2026, 12, 11)
    assert add_business_days(friday, 1) == date(2026, 12, 14)


def test_weekend_plus_one_business_day_is_tuesday():
    saturday = date(2026, 12, 12)
    assert add_business_days(saturday, 1) == date(2026, 12, 14)
    assert add_business_days(saturday, 2) == date(2026, 12, 15)


def test_zero_business_days_rolls_weekend_forward():
    assert add_business_days(date(2026, 12, 13), 0) == date(2026, 12, 14)
    assert add_business_days(date(2026, 12, 9), 0) == date(2026, 12, 9)
