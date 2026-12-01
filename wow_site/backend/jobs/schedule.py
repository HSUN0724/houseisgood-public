"""排程的下一次執行時間。

兩個模式：

* `interval`：每隔 N 分鐘（`every_minutes`）。
* `calendar`：指定「月／日／時／分」，空集合代表不限制。

`calendar` 刻意不用 cron 表達式：規則就是這四個欄位，驗證、計算與畫面都用
同一組語意，不必引入 `croniter` 之類的相依。

時間一律用**台北時間**解讀（使用者填的是台灣時間），對外仍回傳 UTC。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")

# 「月=2 日=30」這種永遠不會發生的組合要擋掉。2/29 最壞情況要等 4 年
# （閏日隔天起算），所以視窗取五年；找不到就視為永遠不會執行。
MAX_SEARCH_DAYS = 1830

KIND_INTERVAL = "interval"
KIND_CALENDAR = "calendar"
KINDS = (KIND_INTERVAL, KIND_CALENDAR)


@dataclass(frozen=True)
class Recurrence:
    """指定時間的排程。空集合代表「不限制」。"""

    months: tuple[int, ...] = ()
    days: tuple[int, ...] = ()
    hours: tuple[int, ...] = ()
    minutes: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        # 去重並排序：不論是直接建構或從 JSON 來，行為都一致。
        for name in ("months", "days", "hours", "minutes"):
            values = tuple(sorted({int(value) for value in getattr(self, name)}))
            object.__setattr__(self, name, values)

        # 時與分不可以空：空的「每個小時 × 每分鐘」等於每分鐘跑一次，
        # 幾乎一定是誤觸而不是本意。
        if not self.hours:
            raise ValueError("請至少選擇一個小時")
        if not self.minutes:
            raise ValueError("請至少選擇一個分鐘")

    @classmethod
    def from_dict(cls, value: dict | None) -> "Recurrence":
        data = value or {}
        return cls(
            months=_clean(data.get("months"), 1, 12),
            days=_clean(data.get("days"), 1, 31),
            hours=_clean(data.get("hours"), 0, 23),
            minutes=_clean(data.get("minutes"), 0, 59),
        )

    def to_dict(self) -> dict[str, list[int]]:
        return {
            "months": list(self.months),
            "days": list(self.days),
            "hours": list(self.hours),
            "minutes": list(self.minutes),
        }


def _clean(values: object, low: int, high: int) -> tuple[int, ...]:
    """去重、排序並檢查範圍；`None` 視為空集合。"""

    if values is None:
        return ()
    if not isinstance(values, (list, tuple)):
        raise ValueError("排程欄位必須是數字陣列")

    cleaned: set[int] = set()
    for raw in values:
        if not isinstance(raw, int) or isinstance(raw, bool):
            raise ValueError("排程欄位必須是整數")
        if raw < low or raw > high:
            raise ValueError(f"數值必須介於 {low} 與 {high} 之間")
        cleaned.add(raw)
    return tuple(sorted(cleaned))


def next_run(
    recurrence: Recurrence,
    after: datetime,
) -> datetime | None:
    """嚴格晚於 `after` 的下一次執行時間（UTC）；找不到回 `None`。"""

    if after.tzinfo is None:
        after = after.replace(tzinfo=timezone.utc)
    after = after.astimezone(timezone.utc)

    local_after = after.astimezone(TAIPEI)
    hours = recurrence.hours
    minutes = recurrence.minutes
    months = set(recurrence.months)
    days = set(recurrence.days)

    start: date = local_after.date()
    for offset in range(MAX_SEARCH_DAYS):
        day = start + timedelta(days=offset)
        if months and day.month not in months:
            continue
        if days and day.day not in days:
            continue

        for hour in hours:
            for minute in minutes:
                candidate = datetime(
                    day.year, day.month, day.day, hour, minute, tzinfo=TAIPEI
                )
                # 嚴格大於：`after` 剛好落在某一分鐘時要取下一個。
                if candidate > after:
                    return candidate.astimezone(timezone.utc)

    return None


def next_run_at(
    *,
    kind: str,
    every_minutes: int | None,
    recurrence: dict | None,
    after: datetime,
) -> datetime | None:
    """依排程種類算出下一次執行時間。

    worker 與 service 共用這支，兩邊就不會算出不同的時間。
    """

    if after.tzinfo is None:
        after = after.replace(tzinfo=timezone.utc)

    if kind == KIND_INTERVAL:
        if every_minutes is None:
            return None
        return after + timedelta(minutes=every_minutes)

    if kind == KIND_CALENDAR:
        if recurrence is None:
            return None
        return next_run(Recurrence.from_dict(recurrence), after)

    return None


def upcoming(
    *,
    kind: str,
    every_minutes: int | None,
    recurrence: dict | None,
    after: datetime,
    count: int = 3,
) -> list[datetime]:
    """接下來幾次的執行時間，給畫面上的「下次執行」預覽。"""

    results: list[datetime] = []
    cursor = after
    for _ in range(max(count, 1)):
        following = next_run_at(
            kind=kind,
            every_minutes=every_minutes,
            recurrence=recurrence,
            after=cursor,
        )
        if following is None:
            break
        results.append(following)
        cursor = following
    return results
