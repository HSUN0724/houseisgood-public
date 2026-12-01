import threading
import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request

from backend.config.logging import configure_logging
from backend.config.settings import settings
from backend.routers.admin_admins import router as admin_admins_router
from backend.routers.admin_audit import router as admin_audit_router
from backend.routers.admin_auth import router as admin_auth_router
from backend.routers.admin_dashboard import router as admin_dashboard_router
from backend.routers.admin_jobs import router as admin_jobs_router
from backend.routers.admin_promos import router as admin_promos_router
from backend.routers.assistant import router as assistant_router
from backend.routers.detection import router as detection_router
from backend.routers.favorites import router as favorite_router
from backend.routers.listings import router as listing_router
from backend.routers.search import router as search_router
from backend.routers.meta import router as meta_router
from backend.routers.nimby import router as nimby_router
from backend.routers.promos import router as promo_router
from backend.routers.youbike import router as youbike_router
from backend.routers.auth import router as auth_router
from backend.routers.landlord import router as landlord_router
from backend.version import __version__

configure_logging(level=settings.log_level, log_format=settings.log_format)
logger = structlog.get_logger("main")


def _warmup_detection() -> None:
    """啟動時對預設模型跑一次空推論，避免第一個使用者吃到冷啟延遲。

    任何失敗（相依未裝、權重不存在、裝置異常）都記錄警告後略過，不影響服務啟動。
    """
    try:
        import numpy as np

        from backend.services.detection_service import get_registry

        registry = get_registry()
        if not registry.availability()["available"]:
            logger.warning("detection.warmup.skipped", reason="偵測功能不可用")
            return
        dummy = np.zeros((640, 640, 3), dtype=np.uint8)
        registry.predict(settings.detection_default_model, dummy, settings.detection_conf)
        logger.info("detection.warmup.done", model=settings.detection_default_model)
    except Exception:
        logger.warning("detection.warmup.failed", exc_info=True)


def _warmup_nsfw() -> None:
    """背景拉起常駐審核程序，讓第一次上傳不必等模型載入。
    任何失敗都只記錄警告，不影響網站啟動；真正上傳時仍會 fail closed。
    """
    try:
        from backend.services.landlord_nsfw_service import warmup

        warmup()
    except Exception:
        logger.warning("nsfw.warmup.failed", exc_info=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.detection_enabled and settings.detection_warmup:
        _warmup_detection()
    if settings.landlord_nsfw_enabled:
        # 常駐程序載入 TensorFlow 需要數秒，放到背景避免拖慢啟動。
        threading.Thread(target=_warmup_nsfw, name="nsfw-warmup", daemon=True).start()
    yield


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    debug=settings.debug,
    lifespan=lifespan,
)


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)

    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 1)

    structlog.get_logger("http").info(
        "request",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        duration_ms=duration_ms,
    )
    structlog.contextvars.clear_contextvars()
    return response


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


app.include_router(search_router, prefix="/api")
app.include_router(listing_router, prefix="/api")
app.include_router(favorite_router, prefix="/api")
app.include_router(assistant_router, prefix="/api")
app.include_router(meta_router, prefix="/api")
app.include_router(nimby_router, prefix="/api")
app.include_router(youbike_router, prefix="/api")
app.include_router(promo_router, prefix="/api")
app.include_router(detection_router, prefix="/api")
# 掛上會員路由，網址統一以 /api 開頭。
app.include_router(auth_router, prefix="/api")
# 管理後台：登入與權限依賴（後續 /api/admin/* 共用）。
app.include_router(admin_auth_router, prefix="/api")
# 管理後台：系統儀表板。
app.include_router(admin_dashboard_router, prefix="/api")
# 管理後台：批次任務（排隊與取消；執行由 worker 負責）。
app.include_router(admin_jobs_router, prefix="/api")
# 管理後台：管理員帳號維護與稽核紀錄。
app.include_router(admin_admins_router, prefix="/api")
app.include_router(admin_audit_router, prefix="/api")
app.include_router(admin_promos_router, prefix="/api")
app.include_router(landlord_router, prefix="/api")
