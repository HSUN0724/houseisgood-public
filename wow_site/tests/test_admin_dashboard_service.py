"""儀表板 service 的組裝與「資料新鮮度」判斷（不連資料庫）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from backend.config.settings import Settings
from backend.services import admin_dashboard_service as dashboard
from backend.services.admin_dashboard_service import (
    AdminDashboardService,
    freshness_status,
    start_of_day,
)

UTC = timezone.utc
NOW = datetime(2026, 11, 1, 10, 39, 59, tzinfo=UTC)


def hours_ago(hours: float) -> datetime:
    return NOW - timedelta(hours=hours)


class FakeRepository:
    """記錄呼叫順序與參數，回傳固定數字。"""

    def __init__(self, freshness: dict[str, datetime | None] | None = None) -> None:
        self.calls: list[str] = []
        self.freshness_values = (
            freshness
            if freshness is not None
            else {
                "crawl_scan": hours_ago(40),
                "crawl_detail": hours_ago(41),
                "furniture": hours_ago(2),
                "transit": hours_ago(2),
                "renovation": hours_ago(2),
                "bathroom": hours_ago(2),
            }
        )
        self.listing_kwargs: dict[str, datetime] = {}
        self.member_kwargs: dict[str, datetime] = {}
        self.versions = ["20261102_01"]
        self.landlord = {"unpublished": 1, "published": 0, "withdrawn": 0}
        self.quality_rows: list[dict] = []
        self.quality_total_value = 0
        self.quality_key: str | None = None
        self.listing_activity: tuple[dict, dict] = ({}, {})
        self.member_activity: tuple[dict, dict] = ({}, {})
        self.trend_since: object = None

    def set_statement_timeout(self, milliseconds: int = 5000) -> None:
        self.calls.append("timeout")

    def listing_stats(self, *, day_start, week_start):
        self.calls.append("listing_stats")
        self.listing_kwargs = {"day_start": day_start, "week_start": week_start}
        return {
            "total": 24686,
            "active": 11847,
            "new_today": 0,
            "delisted_today": 0,
            "new_7d": 14247,
        }

    def freshness(self):
        self.calls.append("freshness")
        return self.freshness_values

    def quality(self):
        self.calls.append("quality")
        return {
            "no_renovation": 1057,
            "no_inference": 97,
            "no_image": 83,
            "no_coord": 32,
            "no_transit": 31,
        }

    def member_stats(self, *, day_start, week_start, now):
        self.calls.append("member_stats")
        self.member_kwargs = {
            "day_start": day_start,
            "week_start": week_start,
            "now": now,
        }
        return {
            "users": 10,
            "users_today": 1,
            "active_7d": 10,
            "sessions": 12,
            "favorites": 11,
            "conversations": 27,
        }

    def landlord_by_status(self):
        self.calls.append("landlord_by_status")
        return dict(self.landlord)

    def quality_total(self, key):
        self.quality_key = key
        return self.quality_total_value

    def quality_listings(self, key, *, limit, offset):
        return self.quality_rows[offset : offset + limit]

    def daily_listing_activity(self, *, since):
        self.trend_since = since
        return self.listing_activity

    def daily_member_activity(self, *, since):
        return self.member_activity

    def database_size_bytes(self) -> int:
        self.calls.append("database_size_bytes")
        return 291485375

    def alembic_versions(self):
        self.calls.append("alembic_versions")
        return list(self.versions)


@pytest.fixture
def settings() -> Settings:
    # 不讀 .env，門檻用程式預設值。
    return Settings(_env_file=None)


@pytest.fixture(autouse=True)
def fixed_alembic_head(monkeypatch):
    monkeypatch.setattr(dashboard, "alembic_head", lambda: "20261102_01")


def service(repository: FakeRepository, settings: Settings) -> AdminDashboardService:
    return AdminDashboardService(repository, settings)


# ---- 純函式 ----


@pytest.mark.parametrize(
    ("age_hours", "expected"),
    [
        (0, "ok"),
        (23.9, "ok"),
        (24, "warn"),
        (35.9, "warn"),
        (36, "stale"),
        (100, "stale"),
    ],
)
def test_freshness_status_boundaries(age_hours, expected):
    # 邊界採「達到就算」：剛好 24 小時是黃燈、剛好 36 小時是紅燈。
    assert freshness_status(hours_ago(age_hours), NOW, 24, 36) == expected


def test_freshness_status_never_ran_is_stale():
    # 從沒跑過比資料過期更嚴重，一律紅燈。
    assert freshness_status(None, NOW, 24, 36) == "stale"


def test_start_of_day_uses_taipei_not_utc():
    # UTC 00:30 已是台北 08:30，算「今天」；基準點是台北當天 00:00 = 前一日 UTC 16:00。
    assert start_of_day(datetime(2026, 11, 1, 0, 30, tzinfo=UTC)) == datetime(
        2026, 10, 31, 16, 0, tzinfo=UTC
    )


def test_start_of_day_before_taipei_midnight():
    # UTC 15:59 還是台北 23:59，仍屬同一天。
    assert start_of_day(datetime(2026, 11, 1, 15, 59, tzinfo=UTC)) == datetime(
        2026, 10, 31, 16, 0, tzinfo=UTC
    )


def test_start_of_day_at_taipei_midnight():
    # UTC 16:00 已是台北隔天 00:00，換日。
    assert start_of_day(datetime(2026, 11, 1, 16, 0, tzinfo=UTC)) == datetime(
        2026, 11, 1, 16, 0, tzinfo=UTC
    )


# ---- 組裝 ----


def test_overview_queries_with_taipei_day_and_rolling_week(settings):
    repository = FakeRepository()

    service(repository, settings).overview(now=NOW)

    assert repository.listing_kwargs["day_start"] == datetime(
        2026, 10, 31, 16, 0, tzinfo=UTC
    )
    # 「七日內新增」是滾動七天，不是日曆週。
    assert repository.listing_kwargs["week_start"] == NOW - timedelta(days=7)
    # 會員統計與房源統計必須用同一個「今天」，只有多一個「現在」（判斷 session 是否過期）。
    assert (
        repository.member_kwargs["day_start"]
        == repository.listing_kwargs["day_start"]
    )
    assert repository.member_kwargs["week_start"] == repository.listing_kwargs["week_start"]
    assert repository.member_kwargs["now"] == NOW


def test_overview_sets_statement_timeout_first(settings):
    repository = FakeRepository()

    service(repository, settings).overview(now=NOW)

    # 逾時必須在第一次查詢之前設定，否則慢查詢不受限制。
    assert repository.calls[0] == "timeout"
    assert "listing_stats" in repository.calls


def test_overview_freshness_uses_thresholds_and_order(settings):
    result = service(FakeRepository(), settings).overview(now=NOW)

    keys = [item.key for item in result.freshness]
    assert keys == [
        "crawl_scan",
        "crawl_detail",
        "furniture",
        "transit",
        "renovation",
        "bathroom",
    ]

    by_key = {item.key: item for item in result.freshness}
    assert by_key["crawl_scan"].status == "stale"
    assert by_key["crawl_scan"].stale_hours == settings.admin_freshness_sync_stale_hours
    assert by_key["furniture"].status == "ok"
    assert by_key["furniture"].warn_hours == settings.admin_freshness_sync_warn_hours
    # 40 小時 → 40.0（一位小數）
    assert by_key["crawl_scan"].age_hours == 40.0


def test_sync_chain_items_share_the_same_thresholds(settings):
    # 591 停掉時家具推論與交通距離必然一起停，四項必須共用門檻，
    # 否則 591 已經紅燈、另外兩項還停在黃燈。
    result = service(FakeRepository(), settings).overview(now=NOW)
    by_key = {item.key: item for item in result.freshness}

    pairs = {
        (item.warn_hours, item.stale_hours)
        for key, item in by_key.items()
        if key in {"crawl_scan", "crawl_detail", "furniture", "transit"}
    }
    assert pairs == {(24, 36)}


def test_furniture_inference_uses_sync_thresholds(settings):
    # 36 小時前就該轉紅，不是等到 48 小時。
    for hours, expected in [(30, "warn"), (36, "stale")]:
        repository = FakeRepository(
            freshness={
                "crawl_scan": hours_ago(1),
                "crawl_detail": hours_ago(1),
                "furniture": hours_ago(hours),
                "transit": hours_ago(1),
                "renovation": hours_ago(1),
                "bathroom": hours_ago(1),
            }
        )

        result = service(repository, settings).overview(now=NOW)

        furniture = next(item for item in result.freshness if item.key == "furniture")
        assert furniture.status == expected


def test_model_batch_keeps_its_own_looser_thresholds(settings):
    # 裝潢與乾濕分離是手動批次，40 小時還在正常範圍。
    repository = FakeRepository(
        freshness={
            "crawl_scan": hours_ago(1),
            "crawl_detail": hours_ago(1),
            "furniture": hours_ago(1),
            "transit": hours_ago(1),
            "renovation": hours_ago(40),
            "bathroom": hours_ago(40),
        }
    )

    result = service(repository, settings).overview(now=NOW)
    by_key = {item.key: item for item in result.freshness}

    assert by_key["renovation"].status == "ok"
    assert by_key["renovation"].stale_hours == settings.admin_freshness_model_stale_hours


def test_overview_freshness_handles_never_run(settings):
    repository = FakeRepository(
        freshness={
            "crawl_scan": None,
            "crawl_detail": None,
            "furniture": None,
            "transit": None,
            "renovation": None,
            "bathroom": None,
        }
    )

    result = service(repository, settings).overview(now=NOW)

    assert all(item.status == "stale" for item in result.freshness)
    assert all(item.age_hours is None for item in result.freshness)
    assert all(item.last_at is None for item in result.freshness)


def test_overview_quality_is_ordered_by_impact(settings):
    result = service(FakeRepository(), settings).overview(now=NOW)

    assert [item.key for item in result.quality] == [
        "no_renovation",
        "no_inference",
        "no_image",
        "no_coord",
        "no_transit",
    ]
    assert result.quality[0].count == 1057


def test_overview_system_reports_alembic_in_sync(settings):
    result = service(FakeRepository(), settings).overview(now=NOW)

    assert result.system.alembic_current == "20261102_01"
    assert result.system.alembic_head == "20261102_01"
    assert result.system.alembic_in_sync is True
    assert result.system.app_version


def test_overview_system_flags_alembic_mismatch(settings, monkeypatch):
    monkeypatch.setattr(dashboard, "alembic_head", lambda: "20261103_01")

    result = service(FakeRepository(), settings).overview(now=NOW)

    assert result.system.alembic_in_sync is False


def test_overview_system_flags_unknown_head(settings, monkeypatch):
    # 讀不到程式碼的 head 時不能宣稱一致（例如 alembic.ini 不見了）。
    monkeypatch.setattr(dashboard, "alembic_head", lambda: None)

    result = service(FakeRepository(), settings).overview(now=NOW)

    assert result.system.alembic_in_sync is False


def test_overview_landlord_statuses_are_complete(settings):
    repository = FakeRepository()
    repository.landlord = {"unpublished": 1}

    result = service(repository, settings).overview(now=NOW)

    assert result.landlord.by_status["unpublished"] == 1
    assert result.landlord.by_status["published"] == 0


# ---- 每日趨勢 ----


def test_trends_fills_missing_days_with_zero(settings):
    from datetime import date

    repository = FakeRepository()
    repository.listing_activity = (
        {date(2026, 10, 31): 5, date(2026, 11, 1): 3},
        {date(2026, 10, 31): 2},
    )
    repository.member_activity = ({date(2026, 11, 1): 1}, {date(2026, 11, 1): 4})

    result = service(repository, settings).trends(days=3, now=NOW)

    # NOW = 2026-11-01T10:39Z → 台北 11/01 18:39，三天是 10/30、10/31、11/01。
    assert [point.date for point in result.new_listings] == [
        "2026-10-30",
        "2026-10-31",
        "2026-11-01",
    ]
    assert [point.count for point in result.new_listings] == [0, 5, 3]
    assert [point.count for point in result.delisted] == [0, 2, 0]
    assert [point.count for point in result.new_users] == [0, 0, 1]
    assert [point.count for point in result.logins] == [0, 0, 4]


def test_trends_range_starts_at_taipei_midnight(settings):
    repository = FakeRepository()

    service(repository, settings).trends(days=7, now=NOW)

    # 第一天是台北 10/26 00:00 = UTC 10/25 16:00。
    assert repository.trend_since == datetime(2026, 10, 25, 16, 0, tzinfo=UTC)


def test_trends_clamps_days(settings):
    repository = FakeRepository()

    short = service(repository, settings).trends(days=0, now=NOW)
    long = service(repository, settings).trends(days=500, now=NOW)

    assert short.days == 1
    assert len(short.new_listings) == 1
    assert long.days == 90
    assert len(long.new_listings) == 90


# ---- 品質清單 ----


def test_quality_listings_unknown_key_returns_none(settings):
    assert service(FakeRepository(), settings).quality_listings("nope") is None


def test_quality_listings_paginates_and_labels(settings):
    repository = FakeRepository()
    repository.quality_total_value = 120
    repository.quality_rows = [
        {
            "id": index,
            "title": f"測試 {index}",
            "rent": 25000,
            "address": "台北市大安區",
            "district": "大安區",
            "source_url": f"https://example.com/{index}",
        }
        for index in range(1, 61)
    ]

    result = service(repository, settings).quality_listings(
        "no_coord", page=2, per_page=50
    )

    assert result is not None
    assert result.label == "無座標"
    assert result.total == 120
    assert result.pages == 3
    assert result.page == 2
    assert repository.quality_key == "no_coord"
    assert result.items[0].district == "大安區"


def test_quality_listings_clamps_per_page(settings):
    repository = FakeRepository()
    repository.quality_total_value = 1

    result = service(repository, settings).quality_listings("no_image", per_page=999)

    assert result is not None
    assert result.per_page == 200
