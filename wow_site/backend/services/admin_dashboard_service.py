"""管理後台儀表板：把統計查詢組成人看的回應，並判斷資料新鮮度。

判斷規則集中在這裡（而不是前端或資料庫），好處是：

* 「幾小時算過期」可以在 `settings` 調整，不必改程式；
* 狀態邊界（剛好 24 小時算不算過期）只有一處實作，測試也只測這一份。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

from alembic.config import Config
from alembic.script import ScriptDirectory

from backend.config.settings import PROJECT_ROOT, Settings, settings as default_settings
from backend.repositories.admin_dashboard_repository import (
    LANDLORD_STATUSES,
    AdminDashboardRepository,
)
from backend.schemas.admin_dashboard import (
    AdminDashboardResponse,
    AdminQualityListResponse,
    AdminQualityListing,
    AdminTrendPoint,
    AdminTrendsResponse,
    AdminFreshnessItem,
    AdminLandlordStats,
    AdminListingStats,
    AdminMemberStats,
    AdminQualityItem,
    AdminSystemInfo,
    FreshnessStatus,
)
from backend.version import __version__

# 「今天」一律以台北時間計算：伺服器可能跑在 UTC，但營運人員看的是台灣日期。
TAIPEI = ZoneInfo("Asia/Taipei")

# 「七日內新增」用滾動七天（與搜尋頁的用法一致），不是日曆週。
WEEK = timedelta(days=7)

#: (repository 的欄位, 畫面名稱, 門檻群組)
#: `sync` 是同一條同步鏈：591 停掉時家具推論與交通距離必然一起停，所以共用門檻。
FRESHNESS_SOURCES: tuple[tuple[str, str, str], ...] = (
    ("crawl_scan", "591 列表掃描", "sync"),
    ("crawl_detail", "591 詳情抓取", "sync"),
    ("furniture", "家具推論", "sync"),
    ("transit", "交通距離", "sync"),
    ("renovation", "裝潢等級", "model"),
    ("bathroom", "浴室乾濕分離", "model"),
)

#: (repository 的欄位, 畫面名稱)。順序依「影響筆數多寡」排，最該處理的排前面。
QUALITY_ITEMS: tuple[tuple[str, str], ...] = (
    ("no_renovation", "無裝潢推估"),
    ("no_inference", "無家具推論"),
    ("no_image", "無照片"),
    ("no_coord", "無座標"),
    ("no_transit", "無交通距離"),
)


def start_of_day(now: datetime) -> datetime:
    """`now` 當天在台北時間的 00:00，換算成 UTC。

    例：台北 2026-11-01 08:00（UTC 00:00）→ 回傳 UTC 2026-10-31 16:00。
    """

    local = now.astimezone(TAIPEI)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(
        timezone.utc
    )


def freshness_status(
    last_at: datetime | None,
    now: datetime,
    warn_hours: int,
    stale_hours: int,
) -> FreshnessStatus:
    """依「距上次執行多久」判斷綠／黃／紅。

    邊界採「達到就算」：剛好 24 小時是 `warn`、剛好 36 小時是 `stale`。
    從未執行過（`last_at is None`）一律視為 `stale`——沒有資料比資料過期更嚴重。
    """

    if last_at is None:
        return "stale"

    age_hours = (now - last_at).total_seconds() / 3600
    if age_hours >= stale_hours:
        return "stale"
    if age_hours >= warn_hours:
        return "warn"
    return "ok"


@lru_cache
def alembic_head() -> str | None:
    """程式碼裡最新的 migration 版本。

    只讀 `alembic/versions/` 的檔名與內容，不連資料庫；結果快取一輩子
    （migration 檔不會在執行中改變）。
    """

    try:
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        return ScriptDirectory.from_config(config).get_current_head()
    except Exception:  # pragma: no cover - 只有檔案缺漏或格式錯誤才會走到
        return None


def _as_utc(value: datetime | None) -> datetime | None:
    """把資料庫回來的時間統一成 UTC；沒有時區資訊時視為 UTC。"""

    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class AdminDashboardService:
    """組裝儀表板回應。"""

    def __init__(
        self,
        repository: AdminDashboardRepository,
        settings: Settings | None = None,
    ) -> None:
        self.repository = repository
        self.settings = settings or default_settings

    def overview(self, now: datetime | None = None) -> AdminDashboardResponse:
        """一次查完儀表板需要的所有數字。

        `now` 可注入，測試才不必跟真實時鐘賽跑。
        """

        current = _as_utc(now) if now is not None else datetime.now(timezone.utc)

        self.repository.set_statement_timeout()

        day_start = start_of_day(current)
        week_start = current - WEEK

        listings = self.repository.listing_stats(
            day_start=day_start,
            week_start=week_start,
        )
        members = self.repository.member_stats(
            day_start=day_start,
            week_start=week_start,
            now=current,
        )

        return AdminDashboardResponse(
            generated_at=current,
            listings=AdminListingStats(**listings),
            freshness=self._freshness(current),
            quality=self._quality(),
            members=AdminMemberStats(**members),
            landlord=self._landlord(),
            system=self._system(),
        )

    def trends(
        self, *, days: int = 30, now: datetime | None = None
    ) -> AdminTrendsResponse:
        """近 N 天的每日趨勢（台北時間分日，缺的補 0）。

        直接用既有的 `*_at` 欄位 group by，不維護快照表：實測 30 天 4 條查詢
        合計約 40 ms。`lateterm` 雖然每天被全量覆蓋，但 `first_seen_at`／
        `delisted_at` 是來源資料的一部分，會跟著同步保留，所以可以回溯。
        """

        current = _as_utc(now) if now is not None else datetime.now(timezone.utc)
        days = max(1, min(days, 90))

        # 從「今天」往回推 (days-1) 天，對齊台北時間的日期。
        today = start_of_day(current).astimezone(TAIPEI).date()
        first_day = today - timedelta(days=days - 1)
        since = datetime.combine(first_day, datetime.min.time(), tzinfo=TAIPEI)

        self.repository.set_statement_timeout()
        new_listings, delisted = self.repository.daily_listing_activity(since=since)
        new_users, logins = self.repository.daily_member_activity(since=since)

        def series(values: dict) -> list[AdminTrendPoint]:
            points: list[AdminTrendPoint] = []
            for offset in range(days):
                day = first_day + timedelta(days=offset)
                points.append(
                    AdminTrendPoint(date=day.isoformat(), count=values.get(day, 0))
                )
            return points

        return AdminTrendsResponse(
            generated_at=current,
            days=days,
            new_listings=series(new_listings),
            delisted=series(delisted),
            new_users=series(new_users),
            logins=series(logins),
        )

    def quality_listings(
        self,
        key: str,
        *,
        page: int = 1,
        per_page: int = 50,
    ) -> AdminQualityListResponse | None:
        """某項品質問題的清單；`key` 不認得時回 `None`（router 轉 404）。

        分母與儀表板一致：只算上架中的房源。
        """

        label = dict(QUALITY_ITEMS).get(key)
        if label is None:
            return None

        page = max(1, page)
        per_page = min(max(per_page, 1), 200)

        self.repository.set_statement_timeout()
        total = self.repository.quality_total(key)
        rows = self.repository.quality_listings(
            key, limit=per_page, offset=(page - 1) * per_page
        )

        return AdminQualityListResponse(
            key=key,
            label=label,
            total=total,
            page=page,
            per_page=per_page,
            pages=max(1, -(-total // per_page)),
            items=[AdminQualityListing(**row) for row in rows],
        )

    # ---- 內部組裝 ----

    def _freshness(self, now: datetime) -> list[AdminFreshnessItem]:
        values = self.repository.freshness()
        items: list[AdminFreshnessItem] = []
        for key, label, group in FRESHNESS_SOURCES:
            warn_hours, stale_hours = self._thresholds(group)
            last_at = _as_utc(values.get(key))
            items.append(
                AdminFreshnessItem(
                    key=key,
                    label=label,
                    last_at=last_at,
                    age_hours=(
                        None
                        if last_at is None
                        else round((now - last_at).total_seconds() / 3600, 1)
                    ),
                    warn_hours=warn_hours,
                    stale_hours=stale_hours,
                    status=freshness_status(last_at, now, warn_hours, stale_hours),
                )
            )
        return items

    def _quality(self) -> list[AdminQualityItem]:
        counts = self.repository.quality()
        return [
            AdminQualityItem(key=key, label=label, count=int(counts.get(key, 0)))
            for key, label in QUALITY_ITEMS
        ]

    def _landlord(self) -> AdminLandlordStats:
        """補齊沒有資料的狀態，前端就不用處理「這個狀態不存在」。"""

        counts = self.repository.landlord_by_status()
        return AdminLandlordStats(
            by_status={
                status: int(counts.get(status, 0)) for status in LANDLORD_STATUSES
            }
        )

    def _thresholds(self, group: str) -> tuple[int, int]:
        """(黃燈, 紅燈) 小時數。"""

        pairs = {
            "sync": (
                self.settings.admin_freshness_sync_warn_hours,
                self.settings.admin_freshness_sync_stale_hours,
            ),
            "model": (
                self.settings.admin_freshness_model_warn_hours,
                self.settings.admin_freshness_model_stale_hours,
            ),
        }
        return pairs[group]

    def _system(self) -> AdminSystemInfo:
        versions = self.repository.alembic_versions()
        current = ",".join(versions) if versions else None
        head = alembic_head()
        return AdminSystemInfo(
            db_size_bytes=self.repository.database_size_bytes(),
            alembic_current=current,
            alembic_head=head,
            # 讀不到 head 時不能宣稱「一致」。
            alembic_in_sync=head is not None and current == head,
            app_version=__version__,
            environment=self.settings.environment,
        )
