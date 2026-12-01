"""create wow schema tables

Revision ID: 20261018_01
Revises:
Create Date: 2026-10-18

建立 WOW 挖屋（wow_site/backend）在 PostgreSQL `wow` schema 的資料表。
結構與欄位說明見 docs/db/wow-site-db.md。

備註：
- `wow.mrt_station.location` 為 PostGIS 的 `geography(Point, 4326)`，以原生 SQL
  建立，避免相依 geoalchemy2。
- 房源主體 `house` 只保留來源識別 `(source, source_listing_id)`，不建立指向
  爬蟲原始資料（`lateterm`）的外鍵。
"""

from typing import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261018_01"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "wow"

# 房源類別代碼（沿用 591 爬蟲定義）。
HOUSE_KINDS: list[tuple[int, str]] = [
    (1, "整層住家"),
    (2, "獨立套房"),
    (3, "分租套房"),
    (4, "雅房"),
    (8, "車位"),
    (24, "其他"),
]

# 設備旗標欄位。
FACILITY_FLAGS = [
    "has_refrigerator",
    "has_washing_machine",
    "has_tv",
    "has_air_conditioner",
    "has_water_heater",
    "has_bed",
    "has_wardrobe",
    "has_cable",
    "has_internet",
    "has_gas",
    "has_sofa",
    "has_table",
    "has_balcony",
    "has_elevator",
    "has_parking",
]

# 建立順序即外鍵相依順序；刪除時反向。
TABLES = [
    "house_kind",
    "house",
    "house_feature",
    "house_image",
    "house_text",
    "house_facility",
    "house_stop",
    "mrt_station",
]


def _pk_identity() -> sa.Column:
    return sa.Column(
        "id", sa.BigInteger(), sa.Identity(always=False), primary_key=True
    )


def upgrade() -> None:
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

    # --- 房源類別字典 -----------------------------------------------------
    op.create_table(
        "house_kind",
        sa.Column("code", sa.SmallInteger(), primary_key=True, autoincrement=False),
        sa.Column("name", sa.Text(), nullable=False),
        schema=SCHEMA,
    )
    kinds = ", ".join(f"({code}, '{name}')" for code, name in HOUSE_KINDS)
    op.execute(f"INSERT INTO {SCHEMA}.house_kind (code, name) VALUES {kinds}")

    # --- 房源主體 ---------------------------------------------------------
    op.create_table(
        "house",
        _pk_identity(),
        sa.Column("source", sa.Text(), nullable=False, server_default=sa.text("'591'")),
        sa.Column("source_listing_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column("delisted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("kind", sa.SmallInteger(), nullable=False),
        sa.Column("rent", sa.Integer(), nullable=False),
        sa.Column("pattern_text", sa.Text(), nullable=False),
        sa.Column("sqm_text", sa.Text(), nullable=False),
        sa.Column("floor_text", sa.Text(), nullable=False),
        sa.Column("full_address", sa.Text(), nullable=False),
        sa.Column("pet_text", sa.Text(), nullable=False),
        sa.Column("cook_text", sa.Text(), nullable=False),
        sa.Column("rental_period", sa.Text(), nullable=False),
        sa.Column("upload_text", sa.Text(), nullable=False),
        sa.Column("identity_text", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("upload_date", sa.Date(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("latitude", sa.Double(), nullable=True),
        sa.Column("longitude", sa.Double(), nullable=True),
        sa.Column("geocode_precision", sa.Text(), nullable=True),
        sa.Column("raw_crawled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("rent >= 0", name="ck_house_rent_non_negative"),
        sa.ForeignKeyConstraint(
            ["kind"], [f"{SCHEMA}.house_kind.code"], name="fk_house_kind"
        ),
        sa.UniqueConstraint("source", "source_listing_id", name="uq_house_source"),
        schema=SCHEMA,
    )

    # --- 結構化特徵（1:1） ------------------------------------------------
    op.create_table(
        "house_feature",
        sa.Column("house_id", sa.BigInteger(), nullable=False, primary_key=True),
        sa.Column("district", sa.Text()),
        sa.Column("road", sa.Text()),
        sa.Column("layout_type", sa.Text()),
        sa.Column("bedrooms", sa.SmallInteger()),
        sa.Column("living_rooms", sa.SmallInteger()),
        sa.Column("bathrooms", sa.SmallInteger()),
        sa.Column("area_ping", sa.REAL()),
        sa.Column("rent_per_ping", sa.REAL()),
        sa.Column("allow_student", sa.Boolean()),
        sa.Column("allow_worker", sa.Boolean()),
        sa.Column("allow_family", sa.Boolean()),
        sa.Column("floor_type", sa.Text()),
        sa.Column("current_floor_start", sa.SmallInteger()),
        sa.Column("current_floor_end", sa.SmallInteger()),
        sa.Column("total_floor", sa.SmallInteger()),
        sa.Column("floor_ratio", sa.REAL()),
        sa.Column("is_basement", sa.Boolean()),
        sa.Column("is_rooftop_addition", sa.Boolean()),
        sa.Column("is_whole_building", sa.Boolean()),
        sa.Column("has_mrt", sa.Boolean()),
        sa.Column("mrt_distance_bucket", sa.Text()),
        sa.Column("nearest_mrt_distance_m", sa.Integer()),
        sa.Column("nearest_bus_distance_m", sa.Integer()),
        *[sa.Column(name, sa.Boolean()) for name in FACILITY_FLAGS],
        sa.Column("balcony_count", sa.SmallInteger()),
        sa.Column("facility_score", sa.SmallInteger()),
        sa.Column("pet_allowed", sa.Boolean()),
        sa.Column("cooking_allowed", sa.Boolean()),
        sa.Column("rental_period_months", sa.SmallInteger()),
        sa.Column("shopping_center_count", sa.SmallInteger()),
        sa.Column("restaurant_count", sa.SmallInteger()),
        sa.Column("elementary_school_count", sa.SmallInteger()),
        sa.Column("middle_school_count", sa.SmallInteger()),
        sa.Column("college_count", sa.SmallInteger()),
        sa.Column("nearest_elementary_school_distance_m", sa.Integer()),
        sa.Column("nearest_middle_school_distance_m", sa.Integer()),
        sa.Column("nearest_college_distance_m", sa.Integer()),
        sa.ForeignKeyConstraint(
            ["house_id"],
            [f"{SCHEMA}.house.id"],
            name="fk_house_feature_house",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )

    # --- 圖片 -------------------------------------------------------------
    op.create_table(
        "house_image",
        sa.Column("house_id", sa.BigInteger(), nullable=False),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column(
            "media_type", sa.Text(), nullable=False, server_default=sa.text("'photo'")
        ),
        sa.Column("storage_key", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "media_type IN ('photo', 'video_thumb')", name="ck_house_image_media_type"
        ),
        sa.ForeignKeyConstraint(
            ["house_id"],
            [f"{SCHEMA}.house.id"],
            name="fk_house_image_house",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("house_id", "sort_order", name="pk_house_image"),
        schema=SCHEMA,
    )

    # --- 分類文字 ---------------------------------------------------------
    op.create_table(
        "house_text",
        sa.Column("house_id", sa.BigInteger(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False),
        sa.Column("line_text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["house_id"],
            [f"{SCHEMA}.house.id"],
            name="fk_house_text_house",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "house_id", "category", "sort_order", name="pk_house_text"
        ),
        schema=SCHEMA,
    )

    # --- 設備標籤 ---------------------------------------------------------
    op.create_table(
        "house_facility",
        sa.Column("house_id", sa.BigInteger(), nullable=False),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False),
        sa.Column("tag", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["house_id"],
            [f"{SCHEMA}.house.id"],
            name="fk_house_facility_house",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("house_id", "sort_order", name="pk_house_facility"),
        schema=SCHEMA,
    )

    # --- 鄰近站點（ETL 以 PostGIS 推算） ----------------------------------
    op.create_table(
        "house_stop",
        sa.Column("house_id", sa.BigInteger(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("distance_m", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["house_id"],
            [f"{SCHEMA}.house.id"],
            name="fk_house_stop_house",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "house_id", "mode", "sort_order", name="pk_house_stop"
        ),
        schema=SCHEMA,
    )

    # --- 捷運站（PostGIS） ------------------------------------------------
    op.create_table(
        "mrt_station",
        _pk_identity(),
        sa.Column("operator", sa.Text(), nullable=False),
        sa.Column("station_key", sa.Text(), nullable=False),
        sa.Column("name_zh", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Double(), nullable=False),
        sa.Column("longitude", sa.Double(), nullable=False),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("operator", "station_key", name="uq_mrt_station_key"),
        schema=SCHEMA,
    )
    # PostGIS 幾何欄位與空間索引以原生 SQL 建立。
    op.execute(
        f"ALTER TABLE {SCHEMA}.mrt_station "
        "ADD COLUMN location geography(Point, 4326)"
    )
    op.execute(
        f"CREATE INDEX idx_mrt_station_location ON {SCHEMA}.mrt_station "
        "USING gist (location)"
    )

    # --- 索引 -------------------------------------------------------------
    op.execute(
        f"CREATE INDEX idx_house_active_newest ON {SCHEMA}.house "
        "(upload_date DESC, id) WHERE is_active"
    )
    op.execute(
        f"CREATE INDEX idx_house_active_rent ON {SCHEMA}.house "
        "(rent, id) WHERE is_active"
    )
    op.execute(f"CREATE INDEX idx_house_kind ON {SCHEMA}.house (kind)")
    op.execute(
        f"CREATE INDEX idx_house_feature_district ON {SCHEMA}.house_feature (district)"
    )
    op.execute(
        f"CREATE INDEX idx_house_feature_mrt ON {SCHEMA}.house_feature "
        "(mrt_distance_bucket)"
    )


def downgrade() -> None:
    # 反向刪除所有資料表。保留 schema 本身（`wow.alembic_version` 位於其中）。
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
