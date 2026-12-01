"""補跑房東照片的裝潢與浴室推估。

上傳當下會排入分析，但環境分析程序沒設好、家具分析還沒完成時會失敗；
這支腳本把「還沒完成」的房源再排一次，`sync_591.py all` 每天會自動呼叫。

用法（在 wow_site/ 下）：
    uv run python scripts/analyze_landlord.py --dry-run
    uv run python scripts/analyze_landlord.py --limit 20
"""

import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, text

from backend.config.settings import settings
from backend.models.house import HouseImage
from backend.persistence.db.session import SessionLocal
from backend.services.landlord_environment_service import fingerprint
from backend.services.landlord_photo_pipeline import analyze_landlord_listing

MODES = ("renovation", "bathroom")


def pending_keys(environment: dict | None, keys: list[str]) -> bool:
    """照片換過，或任一部分不是 done/running，就值得再排一次。"""
    data = environment or {}
    if data.get("fingerprint") != fingerprint(keys):
        return True
    return any(
        (data.get(mode) or {}).get("status") not in ("done", "running")
        for mode in MODES
    )


def plan(session) -> list[tuple[int, list[str]]]:
    # `environment_analysis` 刻意不進 ORM 模型（見 landlord_environment_service）。
    listings = session.execute(
        text("select house_id, environment_analysis from wow.landlord_listing")
    ).all()
    images: dict[int, list[str]] = defaultdict(list)
    for house_id, key in session.execute(
        select(HouseImage.house_id, HouseImage.storage_key)
        .where(HouseImage.media_type == "photo")
        .order_by(HouseImage.house_id, HouseImage.sort_order)
    ):
        images[house_id].append(key)
    todo = []
    for house_id, environment in listings:
        keys = images.get(house_id, [])
        # 圖片還沒上傳 SeaweedFS 時沒有 key，子程序抓不到圖。
        if keys and all(keys) and pending_keys(environment, keys):
            todo.append((house_id, keys))
    return todo


def main() -> None:
    parser = argparse.ArgumentParser(description="補跑房東照片分析")
    parser.add_argument("--limit", type=int, help="最多處理幾間")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    # 未啟用居住環境分析時，裝潢／浴室永遠不會變成 done，不必每天重排。
    if not settings.landlord_environment_enabled:
        print("[landlord] 居住環境分析未啟用，跳過補跑")
        return

    with SessionLocal() as session:
        try:
            todo = plan(session)
        except Exception as error:
            raise SystemExit(
                f"[landlord] 無法讀取環境分析資料（先跑 alembic upgrade head？）：{error}"
            )
    if args.limit:
        todo = todo[: args.limit]
    print(f"[landlord] 待補分析 {len(todo)} 間")
    if args.dry_run:
        return

    done = 0
    for house_id, keys in todo:
        try:
            analyze_landlord_listing(house_id, keys)
            done += 1
        except Exception as error:  # 單間失敗不影響其他房源
            print(f"[landlord] {house_id} 失敗：{error}")
    print(f"[landlord] 已處理 {done}/{len(todo)} 間")


if __name__ == "__main__":
    main()
