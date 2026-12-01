"""房東刊登的證據規則：批次完整性、證據快照與人工確認狀態。

只放純函式與領域判斷，不碰 session、HTTP 或物件儲存。service 與
repository 共用同一份定義，避免「run 是否完整」「確認是否過期」
兩套規則各自演化。
"""

from __future__ import annotations

import hashlib
import json


def photo_keys(row) -> set[str]:
    """目前房源的照片 key；影片縮圖不列入辨識證據。"""
    return {
        image.storage_key
        for image in row.house.images
        if image.media_type == "photo"
    }


def group_by_run(records) -> dict[str, list]:
    """把 `(ImageDetection, project_conf)` 依 `run_id` 分組。"""
    runs: dict[str, list] = {}
    for detection, thresholds in records:
        runs.setdefault(detection.run_id, []).append((detection, thresholds))
    return runs


def done_keys(records) -> set[str]:
    """該批已完成的照片 key。"""
    return {
        detection.storage_key
        for detection, _ in records
        if detection.status == "done"
    }


def is_complete(records, keys) -> bool:
    """該批是否每張照片都已完成；沒有照片時不算完成。"""
    return bool(keys) and done_keys(records) == set(keys)


def complete_runs(row, runs) -> list[str]:
    """照片全部完成的 run；舊房源沒有 `analysis_run_id` 時用來唯一回推。"""
    keys = photo_keys(row)
    return [run_id for run_id, records in runs.items() if is_complete(records, keys)]


def resolve_run(row, runs) -> str | None:
    """目前照片對應的 run。

    有 `analysis_run_id` 時一律以它為準（即使不完整，也要能顯示部分結果）；
    舊房源沒有關聯時，只接受唯一且完整的批次，不混用不同 run 的結果。
    """
    if row.analysis_run_id is not None:
        return row.analysis_run_id
    candidates = complete_runs(row, runs)
    return candidates[0] if len(candidates) == 1 else None


def equipment_evidence_snapshot(row, run_id, records) -> str:
    """公開詳情與房東確認 API 使用同一份證據版本，不改寫確認資料。"""
    evidence = {
        "keys": sorted(photo_keys(row)),
        "listing": sorted({item.tag for item in row.house.facilities if item.source == "listing"}),
        "status": row.analysis_status,
        "run_id": run_id,
        "results": sorted(
            [(d.storage_key, d.status, d.detections) for d, _ in records],
            key=lambda record: record[0],
        ),
        "thresholds": records[0][1] if records else None,
    }
    return hashlib.sha256(
        json.dumps(evidence, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def review_status(row, run_id, records) -> str:
    """人工確認是否仍對應目前這批證據。"""
    if row.confirmed_facilities is None:
        return "unconfirmed"
    current = equipment_evidence_snapshot(row, run_id, records)
    return "confirmed" if row.confirmation_snapshot == current else "stale"


def is_inferred(listing, fallback: bool = False) -> bool:
    """`inferred` 旗標：房東刊登看分析狀態，591 看 `app` 的推論資料。"""
    record = getattr(listing, "landlord_record", None)
    return record.analysis_status == "done" if record is not None else fallback


def landlord_inference(row, records):
    """把目前照片的偵測結果整理成公開詳情的設備證據與摘要。

    `records` 為 `(ImageDetection, project_conf)`；位置依現有照片排序，
    不採用辨識當時的 `sort_order`。只採信目前照片皆完成的批次。
    """
    from backend.detection.mapping import facility_tag, threshold_for

    images = sorted(
        (image for image in row.house.images if image.media_type == "photo"),
        key=lambda image: image.sort_order,
    )
    positions = {image.storage_key: index for index, image in enumerate(images, 1)}
    runs = group_by_run(records)
    complete = complete_runs(row, runs)
    run_id = resolve_run(row, runs)
    current = runs.get(run_id, [])
    status = review_status(row, run_id, current)
    if row.analysis_status != "done" or run_id not in complete:
        return {}, None, status

    evidence: dict[str, list[dict]] = {}
    timestamps = []
    for detection, thresholds in runs[run_id]:
        best = {}
        for item in detection.detections:
            label, confidence = item.get("label"), float(item.get("conf", 0))
            name = facility_tag(label)
            if name and confidence >= threshold_for(label, thresholds):
                best[name] = max(best.get(name, 0), confidence)
        for name, confidence in best.items():
            evidence.setdefault(name, []).append({
                "position": positions[detection.storage_key],
                "confidence": round(confidence, 3),
            })
        if detection.updated_at:
            timestamps.append(detection.updated_at)
    for entries in evidence.values():
        entries.sort(key=lambda entry: (-entry["confidence"], entry["position"]))
    summary = {
        "model": "yolo26m",
        "image_count": len(positions),
        "inferred_at": max(timestamps).isoformat() if timestamps else None,
    }
    return evidence, summary, status
