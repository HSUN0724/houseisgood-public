"""批次偵測 `wow.house_image` 的所有照片，並投影到 `wow.house_facility`。

用法（在 `wow_site/` 目錄執行）：

    # 先確認模型與類別對照
    uv run python scripts/detect_house_images.py --show-model

    # 先跑 300 張，量速度
    uv run python scripts/detect_house_images.py --run-name yolo26m_c025 --limit 300

    # 全量；中斷後重下同一條指令即從中斷處續跑
    uv run python scripts/detect_house_images.py --run-name yolo26m_c025

    # 只重建 house_facility（調整門檻後可重跑，不必重新推論）
    uv run python scripts/detect_house_images.py --run-name yolo26m_c025 --project-only

流程（詳見 `docs/design/detection.md`）：

1. 解析模型（可填 catalog 的模型 ID 或權重檔名，例如 `yolo26m_best.pt`）。
2. 建立／載入 `wow.detection_run`（同名 run 必須參數一致，換模型請換 run 名）。
3. 逐批認領尚未處理的照片 → 從 SeaweedFS 讀圖 → 推論 → 寫入
   `wow.image_detection`。每張圖一列，`(run_id, storage_key)` 為主鍵，因此
   重跑不會產生重複列。
4. 全部跑完後，把「所有照片都處理完」的房源投影到 `wow.house_facility`
   （`source = 'vision'`）。

推論門檻固定用低標（預設 0.25）把框全部留下；投影門檻存在
`detection_run.project_conf`，可用 `--project-conf` 覆寫。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.config.settings import settings
from backend.detection import catalog, images, results as detection_results
from backend.detection.labels.house_zh import HOUSE_ZH
from backend.detection.mapping import INFERENCE_CONF, default_project_conf
from backend.detection.registry import DetectionNotAvailable, DetectorRegistry
from backend.persistence.db.session import SessionLocal, engine
from backend.persistence.storage.seaweedfs import create_seaweedfs_storage
from backend.repositories.detection_repository import DetectionRepository, RunConflict
from backend.services.facility_projection import project_run


# ---------------------------------------------------------------------------
# DB 敘述句
# ---------------------------------------------------------------------------

_CLAIM = text(
    """
    SELECT i.house_id, i.sort_order, i.storage_key
    FROM wow.house_image i
    WHERE i.media_type = 'photo'
      AND i.storage_key IS NOT NULL
      AND (CAST(:house_id AS bigint) IS NULL OR i.house_id = :house_id)
      AND NOT EXISTS (
          SELECT 1
          FROM wow.image_detection d
          WHERE d.run_id = :run_id
            AND d.storage_key = i.storage_key
            AND (
                d.status = 'done'
                OR (
                    d.status = 'failed'
                    AND (NOT :retry_failed OR d.attempts >= :max_attempts)
                )
            )
      )
    ORDER BY i.house_id, i.sort_order
    LIMIT :batch
    """
)

_SAVE_PROJECT_CONF = text(
    """
    UPDATE wow.detection_run
    SET project_conf = CAST(:project_conf AS jsonb)
    WHERE run_id = :run_id
    """
)

_TOTAL_PHOTOS = text(
    "SELECT count(*) FROM wow.house_image WHERE media_type = 'photo' AND storage_key IS NOT NULL"
)

_DONE_COUNT = text(
    "SELECT count(*) FROM wow.image_detection WHERE run_id = :run_id AND status = 'done'"
)

# 單一 process 的互斥鎖：同一台機器重複啟動時，第二個會直接退出。
_ADVISORY_LOCK = text("SELECT pg_try_advisory_lock(hashtext(:key))")


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------


def _rows(raw: Iterable) -> list[images.Row]:
    return [images.Row(int(r[0]), int(r[1]), str(r[2])) for r in raw]


def _fmt_seconds(seconds: float) -> str:
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h{minutes:02d}m"
    return f"{minutes}m{secs:02d}s"


def _count(session: Session, stmt, **params) -> int:
    return int(session.execute(stmt, params).scalar() or 0)


def _db_count(stmt, **params) -> int:
    """獨立短交易查一個數字（避免長交易干擾主流程）。"""
    with SessionLocal() as session:
        return _count(session, stmt, **params)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--run-name", help="run 識別碼；同名可續跑。預設 <model_id>_c<conf 去小數點>"
    )
    parser.add_argument(
        "--model",
        default=settings.detection_default_model,
        help="catalog 的模型 ID 或權重檔名（預設讀 DETECTION_DEFAULT_MODEL）",
    )
    parser.add_argument("--conf", type=float, default=INFERENCE_CONF, help="推論門檻")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16, help="每次推論的張數")
    parser.add_argument("--device", default=settings.detection_device)
    parser.add_argument("--house-id", type=int, help="只跑指定房源（測試用）")
    parser.add_argument("--limit", type=int, help="本次最多處理幾張")
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--retry-failed", action="store_true", help="重試失敗且未達上限的圖")
    parser.add_argument(
        "--project-conf",
        help='投影門檻 JSON，例如 \'{"default": 0.5, "mirror": 0.7}\'',
    )
    parser.add_argument("--no-project", action="store_true", help="跑完不投影")
    parser.add_argument("--project-only", action="store_true", help="只重建 house_facility")
    parser.add_argument("--show-model", action="store_true", help="印出模型與類別後結束")
    parser.add_argument("--dry-run", action="store_true", help="只統計待處理張數")
    parser.add_argument("--progress-every", type=int, default=200)
    return parser.parse_args(argv)


def _project_conf(args, base: dict[str, float]) -> dict[str, float]:
    if not args.project_conf:
        return base
    override = json.loads(args.project_conf)
    if "default" in override:
        value = float(override.pop("default"))
        return {label: float(override.get(label, value)) for label in HOUSE_ZH}
    conf = dict(base)
    conf.update({k: float(v) for k, v in override.items()})
    return conf


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    if args.project_only:
        if not args.run_name:
            print("錯誤：--project-only 需要 --run-name", file=sys.stderr)
            return 2
        override = (
            _project_conf(args, default_project_conf()) if args.project_conf else None
        )
        with SessionLocal() as session:
            count = project_run(session, args.run_name, thresholds=override)
            if override is not None:
                # 寫回 run，之後不帶參數的 --project-only 也沿用同一組門檻。
                session.execute(
                    _SAVE_PROJECT_CONF,
                    {
                        "run_id": args.run_name,
                        "project_conf": json.dumps(override, ensure_ascii=False),
                    },
                )
                session.commit()
        print(f"投影完成：{count} 間房")
        return 0

    registry = DetectorRegistry(
        model_dir=settings.detection_model_dir,
        device=args.device,
        max_loaded=1,
        catalog=catalog.DEFAULT_CATALOG,
    )
    try:
        spec = registry.resolve_spec(args.model)
    except DetectionNotAvailable as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 2

    weights_path = Path(settings.detection_model_dir) / spec.weights
    if not weights_path.is_file():
        print(f"錯誤：權重不存在：{weights_path}", file=sys.stderr)
        return 2

    if args.show_model:
        detector = registry.load(spec.id)
        names = getattr(detector, "names", {})
        print(f"model_id     : {spec.id}")
        print(f"weights      : {weights_path}")
        print(f"label_map    : {spec.label_map}")
        print(f"classes ({len(names)}):")
        for class_id, name in sorted(names.items()):
            print(f"  {class_id:2d}  {name:20s} -> {HOUSE_ZH.get(name, '（未對照）')}")
        unmapped = sorted(set(names.values()) - set(HOUSE_ZH))
        if unmapped:
            print(f"警告：以下類別沒有中文對照，投影時會被忽略：{unmapped}")
        return 0

    run_id = args.run_name or f"{spec.id}_c{int(round(args.conf * 100)):03d}"
    sha = detection_results.weights_sha256(weights_path)
    base_conf = default_project_conf()
    project_conf = _project_conf(args, base_conf)

    if args.dry_run:
        # 不建立 run、也不載入模型：只回答「還有幾張要跑」。
        with SessionLocal() as session:
            pending = len(
                _rows(
                    session.execute(
                        _CLAIM,
                        {
                            "run_id": run_id,
                            "house_id": args.house_id,
                            "retry_failed": args.retry_failed,
                            "max_attempts": args.max_attempts,
                            "batch": 10**9,
                        },
                    )
                )
            )
        print(f"待處理：{pending} 張（run={run_id}）")
        return 0

    # 先載入模型並驗證類別，避免跑完才發現標籤對不上。
    detector = registry.load(spec.id)
    names = getattr(detector, "names", {})
    model_labels = sorted(set(names.values()))
    unmapped = sorted(set(model_labels) - set(HOUSE_ZH))
    if unmapped:
        print(
            f"錯誤：模型有未對照的類別 {unmapped}；請先補 "
            "backend/detection/labels/house_zh.py",
            file=sys.stderr,
        )
        return 2
    print(f"模型 {spec.id}：{len(model_labels)} 類，全部有中文對照")

    with SessionLocal() as session:
        repository = DetectionRepository(session)
        try:
            repository.ensure_run(
                run_id=run_id,
                spec=spec,
                sha=sha,
                conf=args.conf,
                imgsz=args.imgsz,
                labels=model_labels,
                project_conf=project_conf,
                report=print,
            )
        except RunConflict as exc:
            raise SystemExit(str(exc)) from exc
        if args.project_conf:
            session.execute(
                _SAVE_PROJECT_CONF,
                {
                    "run_id": run_id,
                    "project_conf": json.dumps(project_conf, ensure_ascii=False),
                },
            )
            session.commit()

    # advisory lock 必須綁在同一條連線上，因此獨立於 Session。
    lock_conn = engine.connect()
    locked = lock_conn.execute(
        _ADVISORY_LOCK, {"key": f"detection:{run_id}"}
    ).scalar()
    if not locked:
        lock_conn.close()
        print(f"錯誤：run {run_id} 已有另一個程序在跑", file=sys.stderr)
        return 3

    storage = create_seaweedfs_storage(settings)
    total = _db_count(_TOTAL_PHOTOS)

    processed = 0
    failed = 0
    started = time.perf_counter()
    next_report = args.progress_every
    session = SessionLocal()
    repository = DetectionRepository(session)
    pool = ThreadPoolExecutor(max_workers=max(1, min(8, args.batch)))

    def claim(remaining: int | None) -> list[images.Row]:
        batch = args.batch if remaining is None else min(args.batch, remaining)
        if batch <= 0:
            return []
        return _rows(
            session.execute(
                _CLAIM,
                {
                    "run_id": run_id,
                    "house_id": args.house_id,
                    "retry_failed": args.retry_failed,
                    "max_attempts": args.max_attempts,
                    "batch": batch,
                },
            )
        )

    def write(items: list[images.Decoded], outputs: dict[str, object] | None = None) -> None:
        outputs = outputs or {}
        payload = []
        for item in items:
            result = outputs.get(item.row.storage_key)
            if result is None:
                payload.append(
                    {
                        "run_id": run_id,
                        "storage_key": item.row.storage_key,
                        "house_id": item.row.house_id,
                        "sort_order": item.row.sort_order,
                        "status": "failed",
                        "detections": "[]",
                        "width": item.width,
                        "height": item.height,
                        "inference_ms": None,
                        "error": item.error or "未取得推論結果",
                    }
                )
                continue
            detections = detection_results.detections_payload(result)
            payload.append(
                {
                    "run_id": run_id,
                    "storage_key": item.row.storage_key,
                    "house_id": item.row.house_id,
                    "sort_order": item.row.sort_order,
                    "status": "done",
                    "detections": json.dumps(detections, ensure_ascii=False),
                    "width": result.image_width,
                    "height": result.image_height,
                    "inference_ms": int(round(result.inference_ms)),
                    "error": None,
                }
            )
        repository.save_results(payload)
        session.commit()

    def infer(items: list[images.Decoded]) -> dict[str, object]:
        good = [item for item in items if item.image is not None]
        if not good:
            return {}
        try:
            results = registry.predict_batch(
                spec.id,
                [item.image for item in good],
                args.conf,
                imgsz=args.imgsz,
            )
            return {item.row.storage_key: r for item, r in zip(good, results)}
        except Exception as batch_exc:
            # 批次失敗（例如單張圖異常）時退回逐張，避免整批一起損失。
            print(f"批次推論失敗，改為逐張：{batch_exc}", file=sys.stderr)
            out: dict[str, object] = {}
            for item in good:
                try:
                    out[item.row.storage_key] = registry.predict_batch(
                        spec.id, [item.image], args.conf, imgsz=args.imgsz
                    )[0]
                except Exception as exc:
                    item.error = f"推論失敗：{exc}"
            return out

    last_report = -1

    def report(done_total: int) -> None:
        nonlocal last_report
        if done_total == last_report:
            return
        last_report = done_total
        elapsed = time.perf_counter() - started
        rate = processed / elapsed if elapsed > 0 else 0.0
        remaining = max(total - done_total, 0)
        eta = remaining / rate if rate > 0 else 0
        print(
            f"[{done_total}/{total}] 本次 {processed} 張、失敗 {failed}、"
            f"{rate:.1f} 張/秒、剩餘約 {_fmt_seconds(eta)}",
            flush=True,
        )

    try:
        while True:
            remaining = None if args.limit is None else args.limit - processed
            if remaining is not None and remaining <= 0:
                break
            rows = claim(remaining)
            if not rows:
                break

            # 同批圖片並行下載／解碼（S3 延遲主導），推論仍由單一鎖序列化。
            decoded = list(pool.map(lambda row: images.decode_one(storage, row), rows))
            results = infer(decoded)
            write(decoded, results)

            processed += len(decoded)
            failed += sum(1 for item in decoded if item.row.storage_key not in results)
            if processed >= next_report:
                done_total = _db_count(_DONE_COUNT, run_id=run_id)
                report(done_total)
                next_report += args.progress_every
    except KeyboardInterrupt:
        print("\n收到中斷，已完成批次皆已寫入；重下同一條指令即可續跑。")
        return 130
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        session.close()
        lock_conn.close()

    done_total = _db_count(_DONE_COUNT, run_id=run_id)
    report(done_total)

    if args.no_project:
        print("已跳過投影（--no-project）")
        return 0

    with SessionLocal() as session:
        count = project_run(session, run_id, thresholds=project_conf)
    print(f"投影完成：{count} 間房")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
