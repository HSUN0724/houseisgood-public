"""把 SeaweedFS 當成私有模型倉庫，materialize 到本機模型目錄。

模型檔（YOLO、joblib、NSFW h5）仍由既有程式以**本地路徑**載入；這個模組只負責
「把檔案從 SeaweedFS 抓到 ``settings.detection_model_dir``」。因此不需要更動
偵測、房東分析或 NSFW 的任何載入流程。

設計重點：

- **不用 manifest**：每個 artifact 的 sha256 直接寫在 ``ARTIFACTS``，物件 key
  由 sha256 決定（內容定址）。即使 bucket 被寫入別的內容，也過不了驗證。
- **原子替換**：先下載到同目錄的 ``.tmp``、驗 sha256，再 ``os.replace()``。
  下載失敗或內容不符時，原本可用的模型檔不會被破壞。
- **flock**：同一台機器同時跑多個 fetch 時，同一個模型只會下載一次。

物件配置（bucket 不对外公開）::

    wow-models/models/<name>/<sha256前12碼>/<filename>
"""

from __future__ import annotations

import hashlib
import os
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.config.settings import Settings
from backend.persistence.storage.base import ObjectStorageError
from backend.persistence.storage.seaweedfs import create_s3_client

try:  # Windows 沒有 flock；本專案部署以 Linux/macOS 為主。
    import fcntl
except ImportError:  # pragma: no cover - 僅 Windows 會走到
    fcntl = None

MODEL_BUCKET = "wow-models"
MODEL_PREFIX = "models"


@dataclass(frozen=True, slots=True)
class ModelArtifact:
    name: str
    filename: str
    sha256: str
    size: int

    @property
    def key(self) -> str:
        return f"{MODEL_PREFIX}/{self.name}/{self.sha256[:12]}/{self.filename}"


# 目前 `data/models` 內的四個檔案。換權重時：更新這裡的 sha256／size，
# 把新檔上傳到對應 key，再執行 `uv run python -m scripts.fetch_models --force`。
ARTIFACTS: tuple[ModelArtifact, ...] = (
    ModelArtifact(
        name="yolo26m",
        filename="yolo26m_best.pt",
        sha256="dd9c10e8d938218f5a58c038687bd3ae8fd57209da60046c306a5f5334862827",
        size=44_073_241,
    ),
    ModelArtifact(
        name="renovation-tier",
        filename="renovation-tier.joblib",
        sha256="97740f112061cc22a202345b6b4d03b78ad336a0479e3b21d79d1777f4db1ae8",
        size=3_385_410,
    ),
    ModelArtifact(
        name="bathroom-dry-wet",
        filename="bathroom-dry-wet.joblib",
        sha256="513f5feb2a751d0dfd92bbc3676f5edab55f8b549b241ce317e0936771fbb3c2",
        size=3_385_423,
    ),
    ModelArtifact(
        name="open-nsfw",
        filename="open_nsfw_weights.h5",
        sha256="14ca261f48bdd88c1eecba96a761bd1579b523adae1b749b0a4ffd8b7ed8babe",
        size=24_221_200,
    ),
)


class ModelUnavailable(ObjectStorageError):
    """模型不存在、下載失敗或內容與預期 sha256 不符。"""


def sha256_file(path: Path) -> str:
    """串流計算檔案 sha256（避免把 44 MB 權重一次讀進記憶體）。"""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@contextmanager
def _file_lock(path: Path):
    """同一台機器避免多個 fetch 同時下載同一個檔。"""
    if fcntl is None:  # pragma: no cover
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


class ModelStore:
    """SeaweedFS → 本機模型目錄的下載器（不涉及任何模型推論）。"""

    def __init__(self, client: Any, bucket: str, cache_dir: Path):
        self._client = client
        self._bucket = bucket
        self._cache_dir = Path(cache_dir)

    def ensure(self, artifact: ModelArtifact, *, force: bool = False) -> tuple[Path, bool]:
        """確保模型存在且 sha256 正確，回傳 ``(路徑, 是否重新下載)``。"""
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        target = self._cache_dir / artifact.filename
        lock = self._cache_dir / ".model-locks" / f"{artifact.name}.lock"

        with _file_lock(lock):
            if not force and target.is_file() and sha256_file(target) == artifact.sha256:
                return target, False

            tmp = self._cache_dir / f".{artifact.filename}.{uuid.uuid4().hex}.tmp"
            try:
                with tmp.open("wb") as handle:
                    self._client.download_fileobj(self._bucket, artifact.key, handle)
                actual = sha256_file(tmp)
                if actual != artifact.sha256:
                    raise ModelUnavailable(
                        f"{artifact.name} sha256 不符：預期 {artifact.sha256}，實際 {actual}"
                    )
                os.replace(tmp, target)
            except ModelUnavailable:
                raise
            except Exception as exc:
                raise ModelUnavailable(
                    f"下載 {artifact.name} 失敗（{self._bucket}/{artifact.key}）：{exc}"
                ) from exc
            finally:
                tmp.unlink(missing_ok=True)
            return target, True

    def ensure_all(self, *, force: bool = False) -> list[tuple[ModelArtifact, Path, bool]]:
        return [(artifact, *self.ensure(artifact, force=force)) for artifact in ARTIFACTS]


def create_model_store(settings: Settings) -> ModelStore:
    """依現有 S3 設定建立下載器；下載目的地沿用 ``DETECTION_MODEL_DIR``。"""
    return ModelStore(
        client=create_s3_client(settings),
        bucket=MODEL_BUCKET,
        cache_dir=Path(settings.detection_model_dir),
    )
