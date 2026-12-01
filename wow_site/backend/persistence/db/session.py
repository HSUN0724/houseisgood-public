import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config.settings import settings

_is_sqlite = settings.database_url.startswith("sqlite")

# `application_name` 會出現在 pg_stat_activity 與慢查詢 log，出事時才看得出
# 是哪個行程。背景批次可用 PGAPPNAME 覆寫（systemd unit 分別設定）。
_connect_args = (
    {"check_same_thread": False}
    if _is_sqlite
    else {"application_name": os.getenv("PGAPPNAME", "wow-backend")}
)

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
