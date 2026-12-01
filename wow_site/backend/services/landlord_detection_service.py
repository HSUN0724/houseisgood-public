"""房東儲存成功後的背景辨識；不共用請求 session，也不更動刊登狀態。"""

import hashlib
import json
import os
from pathlib import Path
import subprocess

from sqlalchemy import select, text, update

import structlog

from backend.config.settings import PROJECT_ROOT, settings
from backend.detection import images as image_tools
from backend.detection import results as detection_results
from backend.detection.labels.house_zh import HOUSE_ZH
from backend.detection.mapping import INFERENCE_CONF, default_project_conf
from backend.models.detection import ImageDetection
from backend.models.house import House, HouseImage, LandlordListing
from backend.persistence.db.session import SessionLocal
from backend.persistence.storage.seaweedfs import create_seaweedfs_storage
from backend.repositories.detection_repository import DetectionRepository
from backend.services.detection_service import get_registry
from backend.services.facility_projection import load_thresholds, project_house

logger = structlog.get_logger("landlord.detection")


def _house(session, house_id, *, lock=False):
    stmt = select(LandlordListing.house_id).join(House, House.id == LandlordListing.house_id).where(
        LandlordListing.house_id == house_id, House.source == "landlord",
    )
    if lock:
        # 與房東編輯使用同一筆 row lock，避免檢查後、彙整前又被換圖。
        stmt = stmt.with_for_update(of=LandlordListing)
    return session.scalar(stmt)


def _images(session, house_id):
    return session.execute(select(HouseImage.sort_order, HouseImage.storage_key).where(
        HouseImage.house_id == house_id, HouseImage.media_type == "photo",
    ).order_by(HouseImage.sort_order)).all()


def _statuses(session, run_id, keys):
    return dict(session.execute(select(ImageDetection.storage_key, ImageDetection.status).where(
        ImageDetection.run_id == run_id, ImageDetection.storage_key.in_(keys),
    )).all())


def analyze_landlord_images(house_id: int, expected_keys: tuple[str, ...]) -> None:
    """BackgroundTasks 入口；可在獨立 Python 執行同一份辨識流程。"""
    if not settings.detection_enabled:
        return
    if not settings.landlord_detection_python:
        _analyze_landlord_images(house_id, expected_keys)
        return
    try:
        # 傳遞網站實際使用的設定，避免子程序讀到不同的 DB、儲存或裝置。
        env = os.environ.copy()
        values = {
            "DEBUG": settings.debug,
            "DATABASE_URL": settings.database_url,
            "DETECTION_ENABLED": settings.detection_enabled,
            "DETECTION_WARMUP": False,
            "DETECTION_DEFAULT_MODEL": "yolo26m",
            "DETECTION_MODEL_DIR": settings.detection_model_dir.resolve(),
            "DETECTION_DEVICE": settings.detection_device,
            "DETECTION_CONF": settings.detection_conf,
            "DETECTION_MIN_CONFIDENCE": settings.detection_min_confidence,
            "DETECTION_HTTP_TIMEOUT": settings.detection_http_timeout,
            "S3_ENDPOINT": settings.s3_endpoint,
            "S3_ACCESS_KEY_ID": settings.s3_access_key_id,
            "S3_SECRET_ACCESS_KEY": settings.s3_secret_access_key.get_secret_value(),
            "S3_BUCKET": settings.s3_bucket,
            "S3_PUBLIC_URL": settings.s3_public_url or "",
        }
        env.update({name: str(value).lower() if isinstance(value, bool) else str(value)
                    for name, value in values.items()})
        # 不 resolve Python 的 symlink，否則可能跳過虛擬環境而用到基礎 Python。
        python = str(Path(settings.landlord_detection_python).expanduser().absolute())
        subprocess.run(
            [python, "-B", "-m", "scripts.landlord_detection_worker"],
            input=json.dumps({"house_id": house_id, "expected_keys": expected_keys}),
            text=True, cwd=PROJECT_ROOT, env=env, check=True,
            timeout=settings.landlord_detection_timeout_seconds,
        )
    except Exception:
        logger.exception("房東獨立辨識程序失敗 house_id=%s；保留房源與照片", house_id)
        _mark_failed(house_id, expected_keys)


def _mark_failed(house_id, expected_keys, run_id=None):
    try:
        with SessionLocal() as session:
            if (_house(session, house_id, lock=True) is not None
                    and {key for _, key in _images(session, house_id)} == set(expected_keys)):
                session.execute(update(LandlordListing).where(
                    LandlordListing.house_id == house_id,
                    # 子程序逾時或啟動失敗，不能覆蓋另一個已成功完成的工作。
                    LandlordListing.analysis_status.in_(["pending", "failed"]),
                ).values(analysis_status="failed", analysis_run_id=run_id))
                session.commit()
    except Exception:
        logger.exception("房東分析失敗狀態未能儲存 house_id=%s", house_id)


def run_job(house_id: int, expected_keys: tuple[str, ...]) -> None:
    """子程序入口的核心；不再經過 `analyze_landlord_images`，避免遞迴啟動。"""
    _analyze_landlord_images(house_id, expected_keys)


def _analyze_landlord_images(house_id: int, expected_keys: tuple[str, ...]) -> None:
    if not settings.detection_enabled:
        return

    saved_run_id = None
    try:
        # 解碼、run 驗證、結果序列化與 UPSERT 都在 backend，與批次共用同一份。
        with SessionLocal() as session:
            if _house(session, house_id) is None:
                return
            images = _images(session, house_id)
            if not expected_keys or {key for _, key in images} != set(expected_keys):
                return

            repository = DetectionRepository(session)
            registry = get_registry()
            spec = registry.resolve_spec("yolo26m")
            sha = detection_results.weights_sha256(settings.detection_model_dir / spec.weights)
            conf, imgsz = INFERENCE_CONF, 640
            labels = sorted(HOUSE_ZH)
            profile = json.dumps([spec.id, sha, conf, imgsz, labels], ensure_ascii=False)
            run_id = "landlord_" + hashlib.sha256(profile.encode()).hexdigest()

            # 不同房源可能同時建立同一份模型設定，先鎖住 run 的建立步驟。
            session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": run_id})
            repository.ensure_run(run_id=run_id, spec=spec, sha=sha, conf=conf,
                                  imgsz=imgsz, labels=labels, project_conf=default_project_conf())
            session.commit()
            saved_run_id = run_id

            # 同一房源的工作依序處理；不能直接跳過，否則新照片工作可能遺失。
            session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
                            {"key": f"landlord-detection:{house_id}"})
            if _house(session, house_id) is None:
                return
            images = _images(session, house_id)
            if {key for _, key in images} != set(expected_keys):
                return
            known = _statuses(session, run_id, expected_keys)
            storage = None
            for order, key in images:
                if not settings.detection_enabled:
                    session.commit()
                    return
                if known.get(key) == "done":
                    continue
                payload = dict(run_id=run_id, storage_key=key, house_id=house_id,
                               sort_order=order, status="failed", detections="[]",
                               width=None, height=None, inference_ms=None, error=None)
                try:
                    if storage is None:
                        storage = create_seaweedfs_storage(settings)
                    decoded = image_tools.decode_one(storage, image_tools.Row(house_id, order, key))
                    if decoded.error:
                        raise ValueError(decoded.error)
                    payload.update(width=decoded.width, height=decoded.height)
                    result = registry.predict_batch(spec.id, [decoded.image], conf, imgsz=imgsz,
                                                    weights_sha256=sha)[0]
                    if any(det.label_en not in HOUSE_ZH for det in result.detections):
                        raise ValueError("模型輸出含未對照的設備類別")
                    payload.update(status="done", detections=json.dumps(detection_results.detections_payload(result)),
                                   width=result.image_width, height=result.image_height,
                                   inference_ms=int(round(result.inference_ms)))
                except Exception as error:
                    payload["error"] = str(error)
                    logger.exception("房東照片辨識失敗 house_id=%s key=%s", house_id, key)
                repository.save_result(payload)

            # 不把失敗或過期工作當作完成，也不以空清單覆蓋仍有效的設備證據。
            current = _house(session, house_id, lock=True)
            latest = _images(session, house_id)
            statuses = _statuses(session, run_id, expected_keys)
            if (settings.detection_enabled and current is not None
                    and {key for _, key in latest} == set(expected_keys)):
                complete = all(statuses.get(key) == "done" for key in expected_keys)
                if complete:
                    project_house(session, run_id, house_id, load_thresholds(session, run_id))
                session.execute(update(LandlordListing).where(LandlordListing.house_id == house_id).values(
                    analysis_status="done" if complete else "failed", analysis_run_id=run_id,
                ))
            session.commit()
    except (Exception, SystemExit):
        # 已儲存房源與照片不屬於此交易；背景錯誤不可反向清理它們。
        logger.exception("房東背景辨識未完成 house_id=%s；保留房源與照片供補跑", house_id)
        # 模型初始化或彙整失敗也要反映在分析狀態；只更新仍使用同一批照片的房源。
        _mark_failed(house_id, expected_keys, saved_run_id)
