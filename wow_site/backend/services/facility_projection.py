"""把 `wow.image_detection` 的結果投影到 `wow.house_facility`。

投影是**可重入**的：對一間房先刪掉 `source = 'vision'` 的列，再依聚合結果重新
插入。因此可以隨時中斷、重跑，或只調整門檻後重跑（不必重新推論）。

只投影「整棟房都跑完」的房子：每張照片都要有 `done`，或已重試到上限的 `failed`。
避免中途出現半套標籤。
"""

from __future__ import annotations

from collections.abc import Mapping

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.detection.mapping import aggregate_tags, default_project_conf

__all__ = ["complete_houses", "load_thresholds", "project_house", "project_run"]

_SAVE_RUN_FINISHED = text(
    "UPDATE wow.detection_run SET finished_at = now() WHERE run_id = :run_id"
)

# 回傳「所有照片都已處理完」的房源。`failed` 且 attempts 用盡者視為已完成，
# 否則一張壞圖會讓整間房永遠投影不到。
_COMPLETE_HOUSES = text(
    """
    SELECT p.house_id
    FROM (
        SELECT house_id
        FROM wow.house_image
        WHERE media_type = 'photo' AND storage_key IS NOT NULL
        GROUP BY house_id
    ) AS p
    WHERE NOT EXISTS (
        SELECT 1
        FROM wow.house_image i
        WHERE i.house_id = p.house_id
          AND i.media_type = 'photo'
          AND i.storage_key IS NOT NULL
          AND NOT EXISTS (
              SELECT 1
              FROM wow.image_detection d
              WHERE d.run_id = :run_id
                AND d.storage_key = i.storage_key
                AND (
                    d.status = 'done'
                    OR (d.status = 'failed' AND d.attempts >= :max_attempts)
                )
          )
    )
    ORDER BY p.house_id
    """
)

_HOUSE_DETECTIONS = text(
    """
    SELECT d.detections
    FROM wow.image_detection d
    JOIN wow.house_image i ON i.storage_key = d.storage_key
    WHERE d.run_id = :run_id
      AND i.house_id = :house_id
      AND i.media_type = 'photo'
      AND d.status = 'done'
    """
)

_RUN_PROGRESS = text(
    """
    SELECT
        (SELECT count(*)
         FROM wow.house_image
         WHERE media_type = 'photo' AND storage_key IS NOT NULL) AS total,
        (SELECT count(*)
         FROM wow.image_detection d
         JOIN wow.house_image i ON i.storage_key = d.storage_key
         WHERE d.run_id = :run_id
           AND i.media_type = 'photo'
           AND (d.status = 'done'
                OR (d.status = 'failed' AND d.attempts >= :max_attempts))) AS finished
    """
)

_DELETE_VISION = text(
    "DELETE FROM wow.house_facility WHERE house_id = :house_id AND source = 'vision'"
)

_INSERT_VISION = text(
    """
    INSERT INTO wow.house_facility (house_id, source, sort_order, tag)
    VALUES (:house_id, 'vision', :sort_order, :tag)
    """
)


def load_thresholds(session: Session, run_id: str) -> dict[str, float]:
    """讀取該 run 的投影門檻；未設定時用預設值（0.5，嚴格類別 0.6）。"""
    row = session.execute(
        text("SELECT project_conf FROM wow.detection_run WHERE run_id = :run_id"),
        {"run_id": run_id},
    ).first()
    if row is None:
        raise KeyError(f"找不到 run：{run_id}")
    return dict(row[0]) if row[0] else default_project_conf()


def complete_houses(
    session: Session, run_id: str, *, max_attempts: int = 3, limit: int | None = None
) -> list[int]:
    """列出所有照片都已處理完的房源。"""
    sql = _COMPLETE_HOUSES
    params: dict[str, object] = {"run_id": run_id, "max_attempts": max_attempts}
    if limit is not None:
        sql = text(str(_COMPLETE_HOUSES) + " LIMIT :limit")
        params["limit"] = limit
    return [row[0] for row in session.execute(sql, params)]


def project_house(
    session: Session,
    run_id: str,
    house_id: int,
    thresholds: Mapping[str, float] | None = None,
) -> list[str]:
    """重建單一房源的 vision 標籤，回傳寫入的中文標籤（已排序）。"""
    rows = session.execute(
        _HOUSE_DETECTIONS, {"run_id": run_id, "house_id": house_id}
    ).all()
    tags = aggregate_tags((row[0] or [] for row in rows), thresholds)

    session.execute(_DELETE_VISION, {"house_id": house_id})
    if tags:
        session.execute(
            _INSERT_VISION,
            [
                {"house_id": house_id, "sort_order": order, "tag": tag}
                for order, (tag, _conf) in enumerate(tags)
            ],
        )
    return [tag for tag, _conf in tags]


def project_run(
    session: Session,
    run_id: str,
    *,
    thresholds: Mapping[str, float] | None = None,
    max_attempts: int = 3,
    limit: int | None = None,
    mark_finished: bool = True,
) -> int:
    """投影所有「已完成」的房源，回傳處理的房源數。

    `finished_at` 只在**全部照片**都處理完後才寫入；只跑一部分時保持 NULL，
    方便判斷這個 run 是否還能續跑。
    """
    if thresholds is None:
        thresholds = load_thresholds(session, run_id)

    house_ids = complete_houses(
        session, run_id, max_attempts=max_attempts, limit=limit
    )
    for house_id in house_ids:
        project_house(session, run_id, house_id, thresholds)
        session.commit()

    if mark_finished and limit is None:
        progress = session.execute(
            _RUN_PROGRESS, {"run_id": run_id, "max_attempts": max_attempts}
        ).one()
        if progress.finished >= progress.total:
            session.execute(_SAVE_RUN_FINISHED, {"run_id": run_id})
            session.commit()
    return len(house_ids)
