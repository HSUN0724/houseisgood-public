"""`wow.detection_run` 與 `wow.image_detection` 的寫入與查詢。

批次偵測與房東背景辨識共用同一組 run 驗證與 UPSERT 敘述，避免兩邊
各自維護一份 SQL。查詢方法（`image_url`、`landlord_detection_rows`）
供 HTTP 偵測與房東詳情使用。
"""

from __future__ import annotations

import json

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.models.detection import DetectionRun, ImageDetection
from backend.models.house import HouseImage, LandlordListing


class RunConflict(ValueError):
    """同名 run 的參數與本次不同。"""


_GET_RUN = text(
    """
    SELECT model_id, weights, weights_sha256, conf, imgsz, labels, project_conf
    FROM wow.detection_run
    WHERE run_id = :run_id
    """
)

_INSERT_RUN = text(
    """
    INSERT INTO wow.detection_run
        (run_id, model_id, weights, weights_sha256, conf, imgsz, labels, project_conf)
    VALUES
        (:run_id, :model_id, :weights, :weights_sha256, :conf, :imgsz,
         CAST(:labels AS jsonb), CAST(:project_conf AS jsonb))
    """
)

_UPSERT = text(
    """
    INSERT INTO wow.image_detection (
        run_id, storage_key, house_id, sort_order, status, detections,
        width, height, inference_ms, attempts, error, updated_at
    ) VALUES (
        :run_id, :storage_key, :house_id, :sort_order, :status,
        CAST(:detections AS jsonb), :width, :height, :inference_ms, 1, :error, now()
    )
    ON CONFLICT (run_id, storage_key) DO UPDATE SET
        house_id     = EXCLUDED.house_id,
        sort_order   = EXCLUDED.sort_order,
        status       = EXCLUDED.status,
        detections   = EXCLUDED.detections,
        width        = EXCLUDED.width,
        height       = EXCLUDED.height,
        inference_ms = EXCLUDED.inference_ms,
        attempts     = wow.image_detection.attempts + 1,
        error        = EXCLUDED.error,
        updated_at   = now()
    """
)


class DetectionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # ---- run 與結果寫入 ----

    def ensure_run(self, *, run_id: str, spec, sha: str, conf: float, imgsz: int,
                   labels: list[str], project_conf: dict[str, float], report=None) -> None:
        row = self.session.execute(_GET_RUN, {"run_id": run_id}).first()
        if row is None:
            self.session.execute(_INSERT_RUN, {
                "run_id": run_id,
                "model_id": spec.id,
                "weights": spec.weights,
                "weights_sha256": sha,
                "conf": conf,
                "imgsz": imgsz,
                "labels": json.dumps(labels),
                "project_conf": json.dumps(project_conf),
            })
            self.session.commit()
            if report:
                report(f"建立 run：{run_id}（model_id={spec.id}, weights={spec.weights}）")
            return

        existing = {
            "model_id": row[0],
            "weights": row[1],
            "weights_sha256": row[2],
            "conf": float(row[3]),
            "imgsz": int(row[4]),
            "labels": list(row[5] or []),
        }
        expected = {
            "model_id": spec.id,
            "weights": spec.weights,
            "weights_sha256": sha,
            "conf": float(conf),
            "imgsz": int(imgsz),
            "labels": list(labels),
        }
        diff = {key: (existing[key], expected[key]) for key in expected
                if existing[key] != expected[key]}
        if diff:
            detail = "、".join(f"{key}（DB={was!r}，本次={now!r}）" for key, (was, now) in diff.items())
            raise RunConflict(
                f"run {run_id} 的參數與本次不同：{detail}\n"
                "請換一個 --run-name（例如加上日期或門檻），不要覆蓋既有結果。"
            )
        if report:
            report(f"續跑既有 run：{run_id}")

    def save_result(self, payload: dict) -> None:
        """UPSERT 單張結果；交易由呼叫端提交。"""
        self.session.execute(_UPSERT, payload)

    def save_results(self, payloads: list[dict]) -> None:
        """UPSERT 一批結果（executemany）；交易由呼叫端提交。"""
        if payloads:
            self.session.execute(_UPSERT, payloads)

    # ---- 查詢 ----

    def image_url(self, house_id: int, sort_order: int) -> str | None:
        """依 `(house_id, sort_order)` 反查圖片網址，供偵測功能使用。

        只取 `media_type = 'photo'`：YouTube 縮圖（`video_thumb`）不參與偵測。
        """
        stmt = select(HouseImage.url).where(
            HouseImage.house_id == house_id,
            HouseImage.sort_order == sort_order,
            HouseImage.media_type == "photo",
        )
        return self.session.scalar(stmt)

    def landlord_detection_rows(self, row: LandlordListing):
        """房東照片在 yolo26m 的偵測結果（含該 run 的投影門檻）。"""
        keys = [image.storage_key for image in row.house.images if image.media_type == "photo"]
        if not keys or (row.analysis_run_id is None and row.analysis_status != "done"):
            return []
        stmt = select(ImageDetection, DetectionRun.project_conf).join(
            DetectionRun, DetectionRun.run_id == ImageDetection.run_id,
        ).where(
            ImageDetection.house_id == row.house_id,
            ImageDetection.storage_key.in_(keys), DetectionRun.model_id == "yolo26m",
        )
        if row.analysis_run_id is not None:
            stmt = stmt.where(ImageDetection.run_id == row.analysis_run_id)
        return list(self.session.execute(stmt).all())

    def detection_records(self, house_id: int, run_id: str, keys):
        """某個 run 在指定照片上的偵測結果（供浴室候選判斷）。"""
        return list(self.session.scalars(select(ImageDetection).where(
            ImageDetection.house_id == house_id,
            ImageDetection.run_id == run_id,
            ImageDetection.storage_key.in_(keys),
        )).all())
