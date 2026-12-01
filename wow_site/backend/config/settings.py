from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_DIR = PROJECT_ROOT / "data" / "models"

# 網站正式資料位於 PostgreSQL 的 `wow` schema（結構見 docs/db/wow-site-db.md）。
# 實際連線資訊由 `.env` 的 DATABASE_URL 提供；此預設值僅為本機開發的起點，
# 刻意不含帳密。
DEFAULT_DATABASE_URL = "postgresql+psycopg://localhost:5432/wow"

class Settings(BaseSettings):
    app_name: str = "WOW 挖屋"
    environment: str = "dev"
    debug: bool = False
    database_url: str = DEFAULT_DATABASE_URL
    # 與 `schemas/search.py` 的預設值一致；18 可被 1、2、3 整除（見該處說明）。
    page_size: int = 18
    # 房東功能尚未開放；確認隔離測試環境並完成 migration 後才手動啟用。
    landlord_enabled: bool = False
    # 選填：房東背景辨識使用的獨立 Python；不設定則沿用網站環境。
    landlord_detection_python: str | None = None
    landlord_detection_timeout_seconds: float = Field(default=600.0, gt=0)

    # 日誌
    log_level: str = "INFO"
    log_format: str = "console"  # console / json

    # 偵測（YOLO）相關。權重檔預設放 data/models/（在 AWS 同樣成立）；
    # 開發機可於 .env 將 detection_model_dir 指到外接碟。
    detection_enabled: bool = True
    detection_model_dir: Path = DEFAULT_MODEL_DIR
    detection_default_model: str = "yolo26m"  # 可填模型 ID 或權重檔名
    detection_device: str = "auto"  # auto / mps / cpu / cuda
    detection_conf: float = 0.25
    detection_max_loaded_models: int = 5
    detection_warmup: bool = False
    detection_http_timeout: float = 20.0
    # 影像推論結果的可信度門檻；家具篩選與證據顯示共用（與 take5 相同）。
    detection_min_confidence: float = 0.35
    # 裝潢等級分類器（scripts/train_renovation.py 產出的 .joblib）。不在版控內，
    # 部署時與 YOLO 權重一樣手動放置；檔案不存在時同步流程會跳過裝潢推估。
    renovation_model_path: Path = DEFAULT_MODEL_DIR / "renovation-tier.joblib"
    # 浴室乾濕分離分類器（scripts/train_bathroom.py 產出），放置方式同上。
    bathroom_model_path: Path = DEFAULT_MODEL_DIR / "bathroom-dry-wet.joblib"

    # 房東居住環境分析：完成 migration、準備獨立環境與本機權重後才啟用。
    landlord_environment_enabled: bool = False
    landlord_environment_python: str | None = None
    landlord_environment_timeout_seconds: float = Field(default=600.0, gt=0)

    # 房東照片安全審核：獨立 CPU 環境，預設停用，不在 API 程序載入模型。
    landlord_nsfw_enabled: bool = False
    landlord_nsfw_python: str | None = None
    landlord_nsfw_model_path: Path = DEFAULT_MODEL_DIR / "open_nsfw_weights.h5"
    landlord_nsfw_timeout_seconds: float = Field(default=180.0, gt=0)
    # 常駐審核程序的 Unix socket；模型只載入一次，第一次需要時自動拉起。
    landlord_nsfw_socket: Path = PROJECT_ROOT / "data" / "run" / "nsfw.sock"
    # 冷啟動要載入 TensorFlow 與權重，等待上限比單次請求寬鬆。
    landlord_nsfw_start_timeout_seconds: float = Field(default=30.0, gt=0)

    # ---- AI 租屋助手 ----
    # Gemini 金鑰與模型；未設定金鑰時助手回 503，其他功能不受影響。
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"
    assistant_rate_limit: int = 20
    assistant_rate_window_seconds: int = 3600

    # 物件儲存（SeaweedFS 的 S3 gateway）。圖片二進位檔存於此，資料庫只存物件
    # key（見 docs/design/storage.md）。環境變數為 S3_ENDPOINT、S3_ACCESS_KEY_ID、
    # S3_SECRET_ACCESS_KEY、S3_BUCKET、S3_PUBLIC_URL。
    s3_endpoint: str = "http://localhost:8333"
    s3_access_key_id: str = ""
    s3_secret_access_key: SecretStr = SecretStr("")
    s3_bucket: str = "rental-images"
    # 對外（瀏覽器）看圖的網址前綴。未設定時沿用 s3_endpoint；部署時若兩者不同
    # （例如後端走內網、瀏覽器走公網），才需要另外指定。
    s3_public_url: str | None = None
    # 自架 Nominatim（scripts/sync_591.py geocode 用）；對應 scripts/nominatim.yml 的 8082。
    nominatim_url: str = "http://localhost:8082"
    # TDX 運輸資料（scripts/import_bus_stops.py 匯入新北市公車站牌）。
    # 未設定金鑰時同步流程跳過這一步；兩種變數名稱都接受（舊版 .env 用 TDX_CLIENTID）。
    tdx_client_id: str = Field(
        default="", validation_alias=AliasChoices("TDX_CLIENT_ID", "TDX_CLIENTID")
    )
    tdx_client_secret: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("TDX_CLIENT_SECRET", "TDX_SECRET"),
    )
    # ---- 會員驗證 ----

    # 驗證碼的 HMAC 密鑰，實際值由 .env 提供。
    # 暫時允許空值，避免尚未設定時影響既有功能啟動；
    # 寄驗證碼功能接上時，會檢查不可為空。
    auth_code_secret: SecretStr = SecretStr("")

    # 註冊驗證碼：五分鐘有效、六十秒後才能重寄。
    auth_code_ttl_seconds: int = 300
    auth_code_resend_seconds: int = 60

    # 每次寄碼後最多允許的錯誤次數，這裡先採五次。
    auth_code_max_attempts: int = 5

    # 一般登入十二小時，記住我三十天。
    auth_session_ttl_seconds: int = 12 * 60 * 60
    auth_remember_ttl_seconds: int = 30 * 24 * 60 * 60

    # 重設密碼連結三十分鐘有效。
    auth_reset_ttl_seconds: int = 30 * 60

    # 開發環境使用 HTTP，暫時關閉 Secure。
    # 正式 HTTPS 環境必須設為 true。
    auth_cookie_secure: bool = False

    # ---- SMTP 寄信設定 ----

    # 郵件伺服器位址，之後依實際寄信服務填寫。
    smtp_host: str = ""

    # 本實作先採用 STARTTLS，預設連接埠為 587。
    smtp_port: int = 587

    # 郵件服務提供的登入帳號與密碼。
    # 部分服務使用應用程式密碼，而非一般登入密碼。
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")

    # 信件的寄件人地址，必須符合郵件服務允許的設定。
    smtp_from_email: str = ""
    smtp_from_name: str = "WOW 挖屋"

    # 連線後升級為加密連線。
    # 正式對外寄信時不可為了排除錯誤而任意關閉。
    smtp_starttls: bool = True

    # 避免郵件伺服器無回應時，請求一直等待。
    smtp_timeout_seconds: int = 10
    
    # 登入失敗鎖定：採用 auth.md 的範例門檻。
    # 連續失敗五次，暫時鎖定十五分鐘。
    auth_login_max_attempts: int = 5
    auth_login_lock_seconds: int = 15 * 60

    # 前端的重設密碼頁，不是後端 API 網址。
    # 由後端設定，避免採用請求者任意提供的網址。
    auth_reset_page_url: str = "http://localhost:3000/reset-password"

    # 允許發起會員操作的網站來源。
    # Origin 只包含協定、主機與連接埠，不包含路徑。
    # 正式部署時，改為團隊實際的 HTTPS 網站來源。
    auth_allowed_origins: list[str] = [
        "https://wow.idv.tw",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:8000",
    ]

    # ---- 管理後台 ----

    # 管理員登入 Cookie 的名稱。與會員的 `wow_session` 分開，
    # 避免會員憑證被當成管理員憑證（見 docs/design/admin.md）。
    admin_cookie_name: str = "wow_admin_session"

    # 絕對效期 8 小時，不做「記住我」。
    admin_session_ttl_seconds: int = 8 * 60 * 60
    # 閒置超過 60 分鐘即失效（後台沒人操作時不必維持登入）。
    admin_session_idle_seconds: int = 60 * 60
    # 每個請求都更新 last_seen_at 會產生大量 UPDATE；
    # 只有距上次更新超過 5 分鐘才寫入。
    admin_session_touch_seconds: int = 5 * 60

    # 連續失敗五次鎖定十五分鐘，與會員規則一致但分開設定。
    admin_login_max_attempts: int = 5
    admin_login_lock_seconds: int = 15 * 60

    # 同一 IP 的登入嘗試上限。
    admin_login_rate_limit: int = 10
    admin_login_rate_window_seconds: int = 5 * 60

    # 管理員密碼長度下限（CLI 與管理員管理頁共用）。
    admin_min_password_length: int = 12
    # 密碼有效期（天）。過期後登入仍可進行，但只能改密碼。
    admin_password_ttl_days: int = 90
    # 距離到期剩幾天時在後台提示。
    admin_password_expiry_warning_days: int = 14
    # 一次性密碼長度（新帳號與重設密碼時產生）。
    admin_initial_password_length: int = 20

    # 儀表板的「資料新鮮度」門檻（小時）：達到 warn 顯示黃燈，達到 stale 顯示紅燈。
    # 同步鏈的四項（591 掃描／詳情、家具推論、交通距離）共用一組：它們同源，
    # 591 停掉時另外兩項必然也停，門檻不該各自漂移。
    admin_freshness_sync_warn_hours: int = 24
    admin_freshness_sync_stale_hours: int = 36
    # 裝潢與乾濕分離是手動跑的模型批次，本來就不常跑。
    admin_freshness_model_warn_hours: int = 72
    admin_freshness_model_stale_hours: int = 24 * 7

    # ---- 批次任務（後台）----

    # worker 必須明確開啟才會啟動。本機的 .env 指向正式 DB 時，
    # 一不小心就會把正式環境的任務拉到自己電腦上跑。
    admin_job_worker_enabled: bool = False

    # worker 每幾秒 tick 一次（領任務、看排程）。
    admin_job_tick_seconds: float = 5.0
    # 執行中的任務每隔幾秒更新心跳與 log 尾端（會影響「即時輸出」的更新頻率）。
    admin_job_heartbeat_seconds: int = 5
    # 閒置時多久寫一次心跳。遠小於 offline 門檻即可，不必每 tick 都寫。
    admin_job_worker_heartbeat_seconds: int = 30
    # 收孤兒任務與清除舊紀錄的頻率（秒）。這兩件事不需要每 5 秒做。
    admin_job_reap_seconds: int = 60
    admin_job_purge_seconds: int = 3600
    # 心跳超過這個秒數沒更新就視為離線；它手上的任務會被標成失敗。
    admin_job_offline_seconds: int = 120

    # 子行程的輸出只留最後幾行／幾個位元組，避免 log 把資料庫撐大
    # （完整輸出留在各機器上）。
    admin_job_log_tail_lines: int = 200
    admin_job_log_tail_bytes: int = 16 * 1024

    # 取消時先送 SIGTERM，等這麼久還沒結束才 SIGKILL。
    admin_job_cancel_grace_seconds: int = 10
    # 已結束的任務紀錄保留幾天。
    admin_job_retention_days: int = 30

    # 任務失敗通知：同一個任務寄過一次後，這段時間內不再重寄（0 = 每次都寄）。
    admin_job_alert_cooldown_minutes: int = 30
    # 通知信裡的「後台」連結。
    admin_base_url: str = "https://wow.idv.tw"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> "Settings":
    return Settings()


settings = get_settings()
