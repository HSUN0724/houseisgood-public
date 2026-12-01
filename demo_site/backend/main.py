import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request

from backend.config.logging import configure_logging
from backend.config.settings import settings
from backend.routers.detection import router as detection_router
from backend.routers.houses import router as house_router
from backend.routers.meta import router as meta_router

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


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.detection_enabled and settings.detection_warmup:
        _warmup_detection()
    yield


app = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)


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


app.include_router(house_router, prefix="/api")
app.include_router(meta_router, prefix="/api")
app.include_router(detection_router, prefix="/api")
