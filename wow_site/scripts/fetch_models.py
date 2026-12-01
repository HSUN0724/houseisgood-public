"""從 SeaweedFS 下載模型檔到本機模型目錄。

    cd wow_site
    uv run python -m scripts.fetch_models           # 只補缺少／sha256 不符的
    uv run python -m scripts.fetch_models --force   # 四個檔全部重新下載

連線資訊沿用 `.env` 的 ``S3_ENDPOINT``／``S3_ACCESS_KEY_ID``／
``S3_SECRET_ACCESS_KEY``；目的地沿用 ``DETECTION_MODEL_DIR``（預設
``data/models/``）。既有程式不需要任何修改。
"""

from __future__ import annotations

import argparse

from backend.config.settings import settings
from backend.persistence.storage.models import (
    ARTIFACTS,
    ModelUnavailable,
    create_model_store,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="從 SeaweedFS 下載模型權重")
    parser.add_argument(
        "--force",
        action="store_true",
        help="即使本機檔案 sha256 相同也重新下載",
    )
    args = parser.parse_args()

    store = create_model_store(settings)
    failed = 0
    for artifact in ARTIFACTS:
        try:
            path, downloaded = store.ensure(artifact, force=args.force)
        except ModelUnavailable as exc:
            # 單一模型失敗不影響其他模型；最後以非 0 表示有檔案沒抓成功。
            failed += 1
            print(f"[失敗] {exc}")
            continue
        state = "下載" if downloaded else "已存在"
        print(f"[{state}] {artifact.name}: {path} ({artifact.size} bytes)")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
