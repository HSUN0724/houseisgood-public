"""把 `wow.image_detection` 匯出成每間房的物件信心矩陣（Excel）。

用法（在 `wow_site/` 目錄執行）：

    uv run python scripts/export_detection_matrix.py --run-name yolo26m_c025

輸出 `data/exports/detection_matrix_<run>.xlsx`，內容：

* **偵測矩陣**：一列一間房，`source_listing_id` + `house_id` + 18 個物件欄。
  每格是該房所有照片的**最高信心**；沒有就空白。
* **物件統計**：每個物件有值的房數、占比、平均／最高／最低信心。
* **說明**：run 參數、筆數、資料來源與判定規則。

列由 `image_detection` 決定（`status = 'done'`）：

* 有框 → 對應欄位有數字。
* 偵測過但零框 → 仍會出現，18 欄空白（`LEFT JOIN LATERAL` 讓空陣列留一列）。
* 只有 `failed` 或沒跑過 → 不出現。

刻意**不設門檻**：`image_detection` 保留的是推論門檻（0.25）以上的框，全部原樣匯出，
要看不同門檻的效果直接在 Excel 篩選即可。
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from backend.detection.labels.house_zh import HOUSE_ZH
from backend.persistence.db.session import SessionLocal

# 一房一列；`LEFT JOIN LATERAL` 讓 detections = '[]' 的圖仍留下一列（label 為 NULL）。
_QUERY = text(
    """
    SELECT h.source_listing_id,
           h.id AS house_id,
           det->>'label' AS label_en,
           max((det->>'conf')::real) AS max_conf
    FROM wow.image_detection d
    JOIN wow.house_image i ON i.storage_key = d.storage_key
    JOIN wow.house h       ON h.id = i.house_id
    LEFT JOIN LATERAL jsonb_array_elements(d.detections) AS det ON TRUE
    WHERE d.run_id = :run_id
      AND d.status = 'done'
      AND i.media_type = 'photo'
    GROUP BY h.source_listing_id, h.id, det->>'label'
    """
)

_RUN_INFO = text(
    """
    SELECT model_id, weights, conf, imgsz, created_at, finished_at
    FROM wow.detection_run
    WHERE run_id = :run_id
    """
)

_PHOTO_COUNTS = text(
    """
    SELECT count(*) FILTER (WHERE status = 'done')   AS done,
           count(*) FILTER (WHERE status = 'failed') AS failed
    FROM wow.image_detection
    WHERE run_id = :run_id
    """
)

# 欄位順序與 `HOUSE_ZH` 相同（模型類別的字母序）。
TAGS: list[tuple[str, str]] = [(en, zh) for en, zh in HOUSE_ZH.items()]

RunKey = tuple[int | None, int]


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="匯出每間房的物件信心矩陣")
    parser.add_argument("--run-name", required=True, help="detection_run.run_id")
    parser.add_argument("--out", help="輸出的 .xlsx 路徑")
    return parser.parse_args(argv)


def load_rows(session, run_id: str) -> dict[RunKey, dict[str, float]]:
    """回傳 {(source_listing_id, house_id): {label_en: max_conf}}。"""
    houses: dict[RunKey, dict[str, float]] = defaultdict(dict)
    for row in session.execute(_QUERY, {"run_id": run_id}):
        key: RunKey = (row.source_listing_id, int(row.house_id))
        conf = row.max_conf
        if row.label_en in HOUSE_ZH and conf is not None:
            houses[key][row.label_en] = float(conf)
        else:
            houses.setdefault(key, {})
    return dict(houses)


def sort_key(item: tuple[RunKey, dict[str, float]]):
    source_id, house_id = item[0]
    return (source_id is None, source_id or 0, house_id)


def build_workbook(
    houses: dict[RunKey, dict[str, float]],
    run_id: str,
    run_info,
    photo_counts,
):
    from openpyxl import Workbook
    from openpyxl.formatting.rule import ColorScaleRule
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()

    # ---------------------------------------------------------------- 偵測矩陣
    ws = wb.active
    ws.title = "偵測矩陣"

    headers = ["source_listing_id", "house_id"] + [zh for _en, zh in TAGS]
    ws.append(headers)

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    ordered = sorted(houses.items(), key=sort_key)
    for (source_id, house_id), labels in ordered:
        values = [labels.get(en) for en, _zh in TAGS]
        ws.append([source_id, house_id, *values])

    last_row = ws.max_row
    last_col = get_column_letter(len(headers))

    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{last_col}{last_row}"

    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 10
    for index in range(3, len(headers) + 1):
        letter = get_column_letter(index)
        ws.column_dimensions[letter].width = 9

    # 數字格式：ID 不帶小數；信心固定三位。
    for row in ws.iter_rows(min_row=2, min_col=1, max_col=2):
        for cell in row:
            cell.number_format = "0"
    for row in ws.iter_rows(min_row=2, min_col=3, max_col=len(headers)):
        for cell in row:
            cell.number_format = "0.000"

    if last_row >= 2:
        data_range = f"C2:{last_col}{last_row}"
        ws.conditional_formatting.add(
            data_range,
            ColorScaleRule(
                start_type="num",
                start_value=0.25,
                start_color="FFFFFF",
                end_type="num",
                end_value=1,
                end_color="63BE7B",
            ),
        )

    # ---------------------------------------------------------------- 物件統計
    stats_ws = wb.create_sheet("物件統計")
    stats_ws.append(
        ["物件", "英文類別", "有值房數", "占比", "平均信心", "最高信心", "最低信心"]
    )
    for cell in stats_ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    total_houses = len(houses)
    for en, zh in TAGS:
        values = [labels[en] for labels in houses.values() if en in labels]
        stats_ws.append(
            [
                zh,
                en,
                len(values),
                (len(values) / total_houses) if total_houses else 0.0,
                (sum(values) / len(values)) if values else None,
                max(values) if values else None,
                min(values) if values else None,
            ]
        )

    stats_ws.freeze_panes = "A2"
    stats_ws.auto_filter.ref = f"A1:G{stats_ws.max_row}"
    widths = {"A": 10, "B": 20, "C": 10, "D": 9, "E": 10, "F": 10, "G": 10}
    for letter, width in widths.items():
        stats_ws.column_dimensions[letter].width = width
    for row in stats_ws.iter_rows(min_row=2, min_col=4, max_col=7):
        for cell in row:
            cell.number_format = "0.0%" if cell.column == 4 else "0.000"

    # ---------------------------------------------------------------- 說明
    info_ws = wb.create_sheet("說明")
    zero_houses = sum(1 for labels in houses.values() if not labels)
    rows = [
        ("run", run_id),
        ("模型", run_info.model_id if run_info else ""),
        ("權重", run_info.weights if run_info else ""),
        ("推論門檻", float(run_info.conf) if run_info else ""),
        ("推論尺寸", int(run_info.imgsz) if run_info else ""),
        ("建立時間", run_info.created_at.isoformat() if run_info else ""),
        ("完成時間", run_info.finished_at.isoformat() if run_info and run_info.finished_at else "（未完成）"),
        ("產生時間", datetime.now().isoformat(timespec="seconds")),
        ("房源列數", total_houses),
        ("其中零框（偵測過、沒找到）", zero_houses),
        ("已偵測照片數", int(photo_counts.done) if photo_counts else 0),
        ("失敗照片數", int(photo_counts.failed) if photo_counts else 0),
        ("資料來源", "wow.image_detection（status = 'done'）"),
        ("列的形成", "至少一張照片有 done 紀錄的房源；零框房源仍會列出"),
        ("格值", "該房所有照片的 max(conf)；沒有就空白"),
        ("門檻", "無。image_detection 已保留推論門檻以上的框，匯出不再過濾"),
    ]
    for key, value in rows:
        info_ws.append([key, value])
    info_ws.column_dimensions["A"].width = 26
    info_ws.column_dimensions["B"].width = 70
    for cell in info_ws["A"]:
        cell.font = Font(bold=True)

    return wb


def main(argv=None) -> int:
    args = parse_args(argv)

    base_dir = Path(__file__).resolve().parents[1]
    out_path = (
        Path(args.out)
        if args.out
        else base_dir / "data" / "exports" / f"detection_matrix_{args.run_name}.xlsx"
    )

    try:
        import openpyxl  # noqa: F401
    except ImportError:
        print(
            "缺少 openpyxl：請先執行 `uv sync`（dev 相依）",
            file=sys.stderr,
        )
        return 2

    with SessionLocal() as session:
        run_info = session.execute(_RUN_INFO, {"run_id": args.run_name}).first()
        if run_info is None:
            print(f"找不到 run：{args.run_name}", file=sys.stderr)
            return 2
        houses = load_rows(session, args.run_name)
        photo_counts = session.execute(
            _PHOTO_COUNTS, {"run_id": args.run_name}
        ).first()

    if not houses:
        print(f"run {args.run_name} 沒有任何 done 的偵測結果", file=sys.stderr)
        return 1

    wb = build_workbook(houses, args.run_name, run_info, photo_counts)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)

    zero = sum(1 for labels in houses.values() if not labels)
    print(f"已匯出 {len(houses)} 間房（零框 {zero} 間）→ {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
