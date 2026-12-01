"""房東居住環境分析：結果獨立保存於 `environment_analysis`、失敗互相隔離。

家具（YOLO）與居住環境（裝潢、浴室）的執行順序由
`backend.services.landlord_photo_pipeline` 協調；這裡只負責單一階段的
認領、執行與保存。
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

import structlog

from backend.config.settings import PROJECT_ROOT, settings
from backend.detection.photo_selection import BATHROOM_HINTS, CANDIDATE_CONFIDENCE, pick_photos
from backend.persistence.db.session import SessionLocal
from backend.repositories.detection_repository import DetectionRepository
from backend.repositories.landlord_repository import LandlordRepository

logger = structlog.get_logger("landlord.environment")


def fingerprint(keys):
    return hashlib.sha256(json.dumps(sorted(set(keys))).encode()).hexdigest()


def current_data(data, keys):
    return data if data.get("fingerprint") == fingerprint(keys) else {"fingerprint": fingerprint(keys)}


def bathroom_candidates(records, keys):
    # 候選尚未全部完成時絕不能把空清單解讀成沒有乾濕分離。
    by_key = {record.storage_key: record for record in records}
    if any(key not in by_key or by_key[key].status != "done" for key in keys):
        raise ValueError("家具照片分析尚未完整完成，暫時無法確認浴室特徵。")
    candidates = []
    for key in keys:
        detections = by_key[key].detections
        if isinstance(detections, str):
            detections = json.loads(detections)
        if any(item.get("label") in BATHROOM_HINTS and item.get("conf", 0) >= CANDIDATE_CONFIDENCE for item in detections):
            candidates.append(key)
    return candidates


def claim(house_id, keys, mode):
    with SessionLocal() as session:
        repository = LandlordRepository(session)
        row, images = repository.locked_landlord_photos(house_id, keys)
        if row is None:
            return None
        data = current_data(repository.environment_data(house_id), keys)
        if data.get(mode, {}).get("status") in ("running", "done"):
            return None
        token = uuid4().hex
        data[mode] = {"status": "running", "token": token}
        repository.save_environment_data(house_id, data)
        session.commit()
        return token, images


def finish(house_id, keys, mode, token, result):
    with SessionLocal() as session:
        repository = LandlordRepository(session)
        row, _ = repository.locked_landlord_photos(house_id, keys)
        if row is None:
            return
        data = repository.environment_data(house_id)
        if data.get("fingerprint") != fingerprint(keys) or data.get(mode, {}).get("token") != token:
            return
        data[mode] = {**result, "token": token}
        repository.save_environment_data(house_id, data)
        session.commit()


def run_worker(mode, photos):
    if not settings.landlord_environment_python:
        raise RuntimeError("尚未設定獨立的居住環境分析環境。")
    env = os.environ.copy()
    env.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "DETECTION_WARMUP": "false",
                "RENOVATION_MODEL_PATH": str(settings.renovation_model_path.resolve()),
                "BATHROOM_MODEL_PATH": str(settings.bathroom_model_path.resolve()),
                "S3_ENDPOINT": settings.s3_endpoint, "S3_BUCKET": settings.s3_bucket,
                "S3_ACCESS_KEY_ID": settings.s3_access_key_id,
                "S3_SECRET_ACCESS_KEY": settings.s3_secret_access_key.get_secret_value(),
                "S3_PUBLIC_URL": settings.s3_public_url or ""})
    try:
        result = subprocess.run(
            [str(Path(settings.landlord_environment_python).expanduser().absolute()), "-B", "-m", "scripts.landlord_environment_worker"],
            input=json.dumps({"mode": mode, "photos": photos}), text=True, cwd=PROJECT_ROOT, env=env,
            capture_output=True, check=True, timeout=settings.landlord_environment_timeout_seconds,
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError("居住環境分析程序失敗：" + (error.stderr or str(error))[-2000:]) from error
    return json.loads(result.stdout)


def analyze_part(house_id, keys, mode):
    claimed = None
    try:
        claimed = claim(house_id, keys, mode)
        if claimed is None:
            return
        token, images = claimed
        if mode == "renovation":
            selected = [key for _, key in pick_photos(images, 6)]
        else:
            with SessionLocal() as session:
                row, _ = LandlordRepository(session).locked_landlord_photos(house_id, keys)
                if row is None:
                    return
                if row.analysis_status != "done" or not row.analysis_run_id:
                    raise ValueError("家具照片分析尚未完整完成，暫時無法確認浴室特徵。")
                records = DetectionRepository(session).detection_records(
                    house_id, row.analysis_run_id, keys,
                )
                selected = bathroom_candidates(records, keys)
        result = run_worker(mode, [{"storage_key": key} for key in selected]) if selected else {"evidence": []}
        finish(house_id, keys, mode, token, {"status": "done", **result})
    except Exception as error:
        logger.exception("房東居住環境分析失敗 house_id=%s part=%s", house_id, mode)
        if claimed:
            try:
                finish(house_id, keys, mode, claimed[0], {"status": "failed", "error": str(error)})
            except Exception:
                logger.exception("無法保存房東環境分析失敗狀態 house_id=%s", house_id)


def mark_equipment_started(house_id, keys):
    try:
        with SessionLocal() as session:
            repository = LandlordRepository(session)
            row, _ = repository.locked_landlord_photos(house_id, keys)
            if row is not None:
                data = current_data(repository.environment_data(house_id), keys)
                data["equipment_started"] = True
                repository.save_environment_data(house_id, data)
                session.commit()
    except Exception:
        logger.exception("無法記錄家具分析進度；不阻止既有 YOLO 工作 house_id=%s", house_id)


def public_result(row, data, keys, storage):
    data = current_data(data, keys)
    def part(name):
        value = data.get(name, {})
        return {"status": value.get("status", "pending"),
                "tier": value.get("tier") if value.get("status") == "done" else None,
                "confirmed": value.get("status") == "done" and any(e["label"] == "dry_wet_separation" for e in value.get("evidence", [])),
                "evidence": [{"url": storage.url(e["storage_key"])} for e in value.get("evidence", [])
                             if value.get("status") == "done" and e["label"] == "dry_wet_separation" and e["storage_key"] in keys],
                "message": "分析未完成，請稍後再試。" if value.get("status") == "failed" else None}
    return {"enabled": settings.landlord_environment_enabled, "equipment_status": ("running" if row.analysis_status == "pending" and data.get("equipment_started") else row.analysis_status),
            "renovation": part("renovation"), "bathroom": part("bathroom")}
