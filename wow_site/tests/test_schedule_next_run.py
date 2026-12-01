"""排程時間計算（`backend/jobs/schedule.py`）的測試。

這是「月／日／時／分」規則唯一的實作，所以邊界都在這裡測：跨月跨年、
不存在的日期、剛好落在執行時間上。
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from backend.jobs.schedule import (
    TAIPEI,
    Recurrence,
    next_run,
    next_run_at,
    upcoming,
)

UTC = timezone.utc
# 台北 2026-11-02 18:00
NOW = datetime(2026, 11, 2, 10, 0, tzinfo=UTC)


def taipei(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    """台北時間 → UTC。"""

    return datetime(year, month, day, hour, minute, tzinfo=TAIPEI).astimezone(UTC)


def test_monthly_first_day_at_three():
    recurrence = Recurrence(days=(1,), hours=(3,), minutes=(0,))

    assert next_run(recurrence, NOW) == taipei(2026, 12, 1, 3, 0)


def test_yearly_runs_next_year_after_passing_this_year():
    recurrence = Recurrence(months=(11,), days=(1,), hours=(3,), minutes=(0,))
    after_taipei_8am = taipei(2026, 11, 1, 8, 0)

    assert next_run(recurrence, after_taipei_8am) == taipei(2027, 11, 1, 3, 0)


def test_day_31_skips_shorter_months():
    # 2026-11 沒有 31 日，下一個 31 日是 12/31。
    recurrence = Recurrence(days=(31,), hours=(3,), minutes=(0,))

    assert next_run(recurrence, NOW) == taipei(2026, 12, 31, 3, 0)


def test_leap_day_uses_next_leap_year():
    recurrence = Recurrence(months=(2,), days=(29,), hours=(3,), minutes=(0,))
    after_2026 = taipei(2026, 3, 1, 0, 0)

    assert next_run(recurrence, after_2026) == taipei(2028, 2, 29, 3, 0)


def test_impossible_date_returns_none():
    recurrence = Recurrence(months=(2,), days=(30,), hours=(3,), minutes=(0,))

    assert next_run(recurrence, NOW) is None


def test_exactly_on_run_time_moves_to_next_one():
    recurrence = Recurrence(hours=(3,), minutes=(0,))
    on_time = taipei(2026, 11, 2, 3, 0)

    # 嚴格大於：剛好落在執行時間時，下一次是隔天。
    assert next_run(recurrence, on_time) == taipei(2026, 11, 3, 3, 0)


def test_multiple_hours_and_minutes_are_sorted():
    recurrence = Recurrence(hours=(21, 9), minutes=(30, 0))
    after = taipei(2026, 11, 2, 9, 10)

    assert next_run(recurrence, after) == taipei(2026, 11, 2, 9, 30)


def test_wildcard_month_and_day_runs_daily():
    recurrence = Recurrence(hours=(3,), minutes=(0,))

    assert next_run(recurrence, taipei(2026, 11, 2, 4, 0)) == taipei(
        2026, 11, 3, 3, 0
    )


# ---- 驗證 ----


def test_hours_and_minutes_are_required():
    with pytest.raises(ValueError):
        Recurrence(hours=(), minutes=(0,))
    with pytest.raises(ValueError):
        Recurrence(hours=(3,), minutes=())


def test_from_dict_cleans_and_validates():
    recurrence = Recurrence.from_dict(
        {"months": [12, 11, 11], "days": [], "hours": [3], "minutes": [30, 0]}
    )

    assert recurrence.months == (11, 12)
    assert recurrence.minutes == (0, 30)
    assert recurrence.to_dict()["hours"] == [3]


@pytest.mark.parametrize(
    "payload",
    [
        {"months": [13], "hours": [3], "minutes": [0]},
        {"days": [0], "hours": [3], "minutes": [0]},
        {"hours": [24], "minutes": [0]},
        {"hours": [3], "minutes": [60]},
        {"hours": "3", "minutes": [0]},
    ],
)
def test_from_dict_rejects_invalid_values(payload):
    with pytest.raises(ValueError):
        Recurrence.from_dict(payload)


# ---- 兩種模式共用的入口 ----


def test_next_run_at_interval_adds_minutes():
    assert next_run_at(
        kind="interval", every_minutes=15, recurrence=None, after=NOW
    ) == datetime(2026, 11, 2, 10, 15, tzinfo=UTC)


def test_next_run_at_calendar_uses_recurrence():
    assert next_run_at(
        kind="calendar",
        every_minutes=None,
        recurrence={"days": [1], "hours": [3], "minutes": [0]},
        after=NOW,
    ) == taipei(2026, 12, 1, 3, 0)


def test_next_run_at_unknown_kind_returns_none():
    assert (
        next_run_at(kind="hourly", every_minutes=None, recurrence=None, after=NOW)
        is None
    )


def test_upcoming_returns_requested_count():
    runs = upcoming(
        kind="calendar",
        every_minutes=None,
        recurrence={"days": [], "hours": [3], "minutes": [0]},
        after=NOW,
        count=3,
    )

    assert [run.astimezone(UTC) for run in runs] == [
        taipei(2026, 11, 3, 3, 0),
        taipei(2026, 11, 4, 3, 0),
        taipei(2026, 11, 5, 3, 0),
    ]
