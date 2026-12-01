from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "house.db"
DEFAULT_MODEL_DIR = PROJECT_ROOT / "data" / "models"


def _default_database_url() -> str:
    """以專案根目錄推導絕對路徑，避免相依於行程的工作目錄。

    使用 SQLite 的 URI 模式並指定 mode=rw：檔案不存在時直接連線失敗，
    而不是像預設行為那樣靜默建立一個空的資料庫檔、讓 API 回傳空結果。
    """
    return f"sqlite:///file:{quote(str(DEFAULT_DB_PATH))}?mode=rw&uri=true"


class Settings(BaseSettings):
    app_name: str = "House Web"
    environment: str = "dev"
    debug: bool = False
    database_url: str = Field(default_factory=_default_database_url)
    page_size: int = 20

    # 日誌
    log_level: str = "INFO"
    log_format: str = "console"  # console / json

    # 偵測（YOLO）相關。權重檔預設放 data/models/（在 AWS 同樣成立）；
    # 開發機可於 .env 將 detection_model_dir 指到外接碟。
    detection_enabled: bool = True
    detection_model_dir: Path = DEFAULT_MODEL_DIR
    detection_default_model: str = "yolo26n"
    detection_device: str = "auto"  # auto / mps / cpu / cuda
    detection_conf: float = 0.25
    detection_max_loaded_models: int = 5
    detection_warmup: bool = False
    detection_http_timeout: float = 20.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> "Settings":
    return Settings()


settings = get_settings()
