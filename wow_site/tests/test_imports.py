"""匯入冒煙測試。

確認套件路徑（`persistence/db`、`utils/image_url_591`）在結構重構後仍可正常
匯入，且 ORM metadata 完整——後者是 Alembic autogenerate 的比對基準。

這些測試不需要資料庫：`backend.main` 的 engine 為延遲連線。
"""

import backend.main  # noqa: F401
import backend.models  # noqa: F401
from backend.persistence.db.base import Base
from backend.utils.image_url_591 import to_thumbnail


WOW_TABLES = {
    "wow.admin_audit_log",
    "wow.admin_job",
    "wow.admin_job_definition",
    "wow.admin_job_edge",
    "wow.admin_job_notification",
    "wow.admin_job_schedule",
    "wow.admin_sessions",
    "wow.admin_users",
    "wow.admin_worker",
    "wow.conversation",
    "wow.conversation_message",
    "wow.detection_run",
    "wow.district_boundary",
    "wow.email_verifications",
    "wow.favorite",
    "wow.house",
    "wow.house_facility",
    "wow.house_feature",
    "wow.house_image",
    "wow.house_kind",
    "wow.listing_bigram",
    "wow.listing_detection",
    "wow.house_stop",
    "wow.house_text",
    "wow.image_detection",
    "wow.listing_photo_feature",
    "wow.landlord_listing",
    "wow.listing_renovation",
    "wow.mrt_station",
    "wow.nimby",
    "wow.password_reset_tokens",
    "wow.place",
    "wow.promo_slide",
    "wow.sessions",
    "wow.users",
}

# 來源資料的唯讀對應：放在同一個 Base 方便共用 Session，但不歸 alembic 管
# （見 alembic/env.py 的 include_object）。
SOURCE_TABLES = {
    "app.image_detections",
    "app.listing_inference",
    "app.listing_transit",
    "lateterm.listing",
    "lateterm.ml_listing_features",
    "lateterm.source_listings",
}


def test_metadata_has_all_tables() -> None:
    tables = set(Base.metadata.tables)
    assert {name for name in tables if name.startswith("wow.")} == WOW_TABLES
    assert SOURCE_TABLES <= tables


def test_to_thumbnail_rewrites_size_token() -> None:
    assert (
        to_thumbnail("https://img1.591.com.tw/house/1.jpg!1000x.water2.jpg")
        == "https://img1.591.com.tw/house/1.jpg!210x158.water2.jpg"
    )


def test_to_thumbnail_keeps_non_591_url() -> None:
    url = "https://i.ytimg.com/vi/abc/hqdefault.jpg"
    assert to_thumbnail(url) == url
