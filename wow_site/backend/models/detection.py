"""影像偵測的持久化模型。

三層結構（見 `docs/design/detection.md`）：

* :class:`DetectionRun` —— 一次執行的參數（模型、權重雜湊、門檻）。
* :class:`ImageDetection` —— **每張圖一列**，是續跑的檢查點，也是標籤的證據來源。
* ``wow.house_facility`` —— 投影後的彙總結果（`source = 'vision'`），供 API／頁面顯示。

``image_detection`` 刻意**不對 `wow.house_image` 設外鍵**：`house_image` 可能被
整個重建（先刪後插），若設了 ``ON DELETE CASCADE``，重建一次就會把十幾萬筆
偵測結果清空。改以 ``storage_key`` 當自然鍵，偵測結果不隨圖片列消失。
"""

from __future__ import annotations

import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.persistence.db.base import Base


class DetectionRun(Base):
    """一次批次偵測的參數與進度。"""

    __tablename__ = "detection_run"
    __table_args__ = (
        CheckConstraint("conf > 0 AND conf < 1", name="ck_detection_run_conf"),
        CheckConstraint("imgsz > 0", name="ck_detection_run_imgsz"),
    )

    run_id: Mapped[str] = mapped_column(Text, primary_key=True)
    model_id: Mapped[str] = mapped_column(Text, nullable=False)
    weights: Mapped[str] = mapped_column(Text, nullable=False)
    weights_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    conf: Mapped[float] = mapped_column(Float, nullable=False)
    imgsz: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("640")
    )
    labels: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    project_conf: Mapped[dict[str, float] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    finished_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    images: Mapped[list[ImageDetection]] = relationship(
        back_populates="run", cascade="all, delete-orphan", passive_deletes=True
    )


class ImageDetection(Base):
    """單張圖的偵測結果（續跑檢查點）。"""

    __tablename__ = "image_detection"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id"],
            ["wow.detection_run.run_id"],
            name="fk_image_detection_run",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status IN ('done', 'failed')", name="ck_image_detection_status"
        ),
        PrimaryKeyConstraint("run_id", "storage_key", name="pk_image_detection"),
        Index("ix_image_detection_run_house", "run_id", "house_id"),
    )

    run_id: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text)
    house_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sort_order: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'done'")
    )
    # [{label, conf, box: [x1, y1, x2, y2]}]，座標為原圖像素。
    detections: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    inference_ms: Mapped[int | None] = mapped_column(Integer)
    attempts: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("1")
    )
    error: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    run: Mapped[DetectionRun] = relationship(back_populates="images")
