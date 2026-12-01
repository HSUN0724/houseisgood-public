"""管理後台儀表板的唯讀統計。

儀表板只顯示計數與「最後一次更新時間」，不涉及任何個資，因此這支
repository 全為 `SELECT`，不需要交易控制以外的手法。

三個注意點：

* **即時查詢，不做快照表**：全部查詢在正式資料量（2.4 萬筆刊登）上約
  0.2 秒，見 `docs/design/admin.md`。做快照只會換來「資料是舊的」的誤解。
* **`wow.landlord_listing` 沒有 ORM 模型**（由 tiao 的 migration 建立），
  先用 `text()` 讀取；等對方補上模型再換掉。
* 查詢一律先設 `statement_timeout`：後台是內部工具，寧可回 500 也不要讓
  一個慢查詢佔住連線。
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import exists, func, select, text
from sqlalchemy.orm import Session

from backend.models.analytics import ListingInference, ListingTransit
from backend.models.interaction import Conversation, Favorite
from backend.models.photo_feature import ListingPhotoFeature
from backend.models.renovation import ListingRenovation
from backend.models.source import Feature, Listing, SourceListing
from backend.models.user import User, UserSession

# 單一請求內所有查詢共用的上限（毫秒）。
STATEMENT_TIMEOUT_MS = 5000

# `wow.landlord_listing` 的狀態值（見 migration 的 ck_landlord_status）。
LANDLORD_STATUSES = ("unpublished", "published", "withdrawn")


def _missing_condition(key: str):
    """「缺某項資料」的 SQL 條件；儀表板計數與清單共用同一份定義。"""

    return {
        "no_renovation": ~exists().where(ListingRenovation.listing_id == Listing.id),
        "no_inference": ~exists().where(ListingInference.listing_id == Listing.id),
        "no_image": func.coalesce(func.cardinality(Listing.images), 0) == 0,
        "no_coord": Listing.latitude.is_(None),
        "no_transit": ~exists().where(ListingTransit.listing_id == Listing.id),
    }[key]


class AdminDashboardRepository:
    """儀表板需要的統計查詢。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def set_statement_timeout(self, milliseconds: int = STATEMENT_TIMEOUT_MS) -> None:
        """限制這個交易內所有查詢的時間。

        `SET LOCAL` 只在交易中有效；Session 的第一個語句會自動開啟交易，
        因此這行必須在查詢之前執行。
        """

        self.session.execute(
            text(f"set local statement_timeout = {int(milliseconds)}")
        )

    # ---- 房源 ----

    def listing_stats(
        self, *, day_start: datetime, week_start: datetime
    ) -> dict[str, int]:
        """總數、上架中、今日新增／下架、七日內新增。

        用 outer join 是因為「沒有來源資料的刊登」也要算進總數；其他四個
        指標則需要來源狀態，沒有來源資料時自然不會被計入。
        """

        stmt = (
            select(
                func.count().label("total"),
                func.count()
                .filter(SourceListing.is_active.is_(True))
                .label("active"),
                func.count()
                .filter(SourceListing.first_seen_at >= day_start)
                .label("new_today"),
                func.count()
                .filter(SourceListing.delisted_at >= day_start)
                .label("delisted_today"),
                func.count()
                .filter(SourceListing.first_seen_at >= week_start)
                .label("new_7d"),
            )
            .select_from(Listing)
            .outerjoin(
                SourceListing,
                SourceListing.source_listing_id == Listing.fk_source_listing_id,
            )
        )
        row = self.session.execute(stmt).one()
        return {key: int(value or 0) for key, value in row._mapping.items()}

    def quality(self) -> dict[str, int]:
        """上架中刊登缺少各項資料的筆數。

        「缺」的定義刻意與搜尋行為一致：沒有座標就上不了地圖、沒有照片就
        沒有卡片圖、沒有推論就不會出現在家具篩選。
        """

        stmt = (
            select(
                func.count().filter(_missing_condition("no_coord")).label("no_coord"),
                func.count().filter(_missing_condition("no_image")).label("no_image"),
                func.count()
                .filter(_missing_condition("no_renovation"))
                .label("no_renovation"),
                func.count()
                .filter(_missing_condition("no_transit"))
                .label("no_transit"),
                func.count()
                .filter(_missing_condition("no_inference"))
                .label("no_inference"),
            )
            .select_from(Listing)
            .join(
                SourceListing,
                SourceListing.source_listing_id == Listing.fk_source_listing_id,
            )
            .where(SourceListing.is_active.is_(True))
        )
        row = self.session.execute(stmt).one()
        return {key: int(value or 0) for key, value in row._mapping.items()}

    # ---- 資料新鮮度 ----

    def freshness(self) -> dict[str, datetime | None]:
        """各批次流程的最後執行時間；從未執行過時為 `None`。

        值全部來自既有的 `*_at` 欄位，不另外維護「上次執行」的紀錄表——
        批次流程本來就會寫入這些時間，儀表板只是把它讀出來。
        """

        stmt = select(
            select(func.max(SourceListing.last_seen_at)).scalar_subquery().label(
                "crawl_scan"
            ),
            select(func.max(Listing.crawled_time)).scalar_subquery().label(
                "crawl_detail"
            ),
            select(func.max(ListingInference.inferred_at)).scalar_subquery().label(
                "furniture"
            ),
            select(func.max(ListingTransit.computed_at)).scalar_subquery().label(
                "transit"
            ),
            select(func.max(ListingRenovation.analyzed_at)).scalar_subquery().label(
                "renovation"
            ),
            select(func.max(ListingPhotoFeature.analyzed_at)).scalar_subquery().label(
                "bathroom"
            ),
        )
        row = self.session.execute(stmt).one()
        return dict(row._mapping)

    # ---- 資料品質清單 ----

    def quality_total(self, key: str) -> int:
        """某項品質問題的筆數（上架中）。"""

        stmt = (
            select(func.count())
            .select_from(Listing)
            .join(
                SourceListing,
                SourceListing.source_listing_id == Listing.fk_source_listing_id,
            )
            .where(SourceListing.is_active.is_(True), _missing_condition(key))
        )
        return int(self.session.scalar(stmt) or 0)

    def quality_listings(
        self, key: str, *, limit: int, offset: int
    ) -> list[dict]:
        """某項品質問題的清單（上架中）；`district` 來自來源特徵表。

        `ml_listing_features` 與 `source_listings` 是 1:1（實測 24,686 筆對
        24,686 筆），所以 join 不會讓筆數膨脹；用 outer join 是為了沒特徵的
        房源也要列得出來。
        """

        stmt = (
            select(
                Listing.id,
                Listing.title,
                Listing.rent,
                Listing.full_address,
                Listing.source_url,
                Feature.district,
            )
            .select_from(Listing)
            .join(
                SourceListing,
                SourceListing.source_listing_id == Listing.fk_source_listing_id,
            )
            .outerjoin(Feature, Feature.source_listing_fk == SourceListing.id)
            .where(SourceListing.is_active.is_(True), _missing_condition(key))
            .order_by(Listing.id)
            .limit(limit)
            .offset(offset)
        )
        return [
            {
                "id": row.id,
                "title": row.title,
                "rent": row.rent,
                "address": row.full_address,
                "district": row.district,
                "source_url": row.source_url,
            }
            for row in self.session.execute(stmt)
        ]

    # ---- 每日趨勢 ----

    def daily_listing_activity(
        self, *, since: datetime
    ) -> tuple[dict[date, int], dict[date, int]]:
        """近 N 天的新增／下架筆數（依台北時間分日）。

        回傳兩個 `{日期: 筆數}`；沒有資料的日期不會出現，由 service 補 0。
        實測 1.4 萬筆／30 天約 10 ms。
        """

        day = func.date(func.timezone("Asia/Taipei", SourceListing.first_seen_at))
        added = self.session.execute(
            select(day.label("day"), func.count())
            .where(SourceListing.first_seen_at >= since)
            .group_by(day)
        ).all()

        removed_day = func.date(
            func.timezone("Asia/Taipei", SourceListing.delisted_at)
        )
        removed = self.session.execute(
            select(removed_day.label("day"), func.count())
            .where(SourceListing.delisted_at >= since)
            .group_by(removed_day)
        ).all()

        return (
            {row[0]: int(row[1]) for row in added},
            {row[0]: int(row[1]) for row in removed},
        )

    def daily_member_activity(
        self, *, since: datetime
    ) -> tuple[dict[date, int], dict[date, int]]:
        """近 N 天的新會員與登入次數（依台北時間分日）。"""

        user_day = func.date(func.timezone("Asia/Taipei", User.created_at))
        users = self.session.execute(
            select(user_day.label("day"), func.count())
            .where(User.created_at >= since)
            .group_by(user_day)
        ).all()

        login_day = func.date(func.timezone("Asia/Taipei", UserSession.created_at))
        logins = self.session.execute(
            select(login_day.label("day"), func.count())
            .where(UserSession.created_at >= since)
            .group_by(login_day)
        ).all()

        return (
            {row[0]: int(row[1]) for row in users},
            {row[0]: int(row[1]) for row in logins},
        )

    # ---- 會員 ----

    def member_stats(
        self, *, day_start: datetime, week_start: datetime, now: datetime
    ) -> dict[str, int]:
        """會員數與使用量；`sessions` 只算仍有效（未撤銷、未過期）的登入。

        `now` 由呼叫端傳入（而不是在這裡呼叫 `datetime.now()`），同一個回應
        裡的「現在」才會一致。
        """

        stmt = select(
            func.count(User.user_id).label("users"),
            func.count().filter(User.created_at >= day_start).label("users_today"),
            func.count().filter(User.last_login_at >= week_start).label("active_7d"),
            select(func.count())
            .select_from(UserSession)
            .where(
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
            )
            .scalar_subquery()
            .label("sessions"),
            select(func.count())
            .select_from(Favorite)
            .scalar_subquery()
            .label("favorites"),
            select(func.count())
            .select_from(Conversation)
            .scalar_subquery()
            .label("conversations"),
        ).select_from(User)
        row = self.session.execute(stmt).one()
        return {key: int(value or 0) for key, value in row._mapping.items()}

    # ---- 房東刊登 ----

    def landlord_by_status(self) -> dict[str, int]:
        """`wow.landlord_listing` 各狀態筆數（可能缺少沒有資料的狀態）。

        只讀計數；聯絡人姓名與電話屬於個資，儀表板不顯示。
        """

        rows = self.session.execute(
            text(
                "select status, count(*) as count from wow.landlord_listing group by status"
            )
        ).all()
        return {str(status): int(count) for status, count in rows}

    # ---- 系統 ----

    def database_size_bytes(self) -> int:
        """目前資料庫的實際大小（含索引）。"""

        result = self.session.execute(
            text("select pg_database_size(current_database())")
        )
        return int(result.scalar_one())

    def alembic_versions(self) -> list[str]:
        """資料庫目前的 alembic 版本；版本表位於 `wow` schema。"""

        rows = self.session.execute(
            text("select version_num from wow.alembic_version order by version_num")
        ).scalars()
        return list(rows)
