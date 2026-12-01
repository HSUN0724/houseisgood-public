"""會員房東 API；預設停用，在任何資料存取前檢查功能開關。"""

import asyncio
from contextlib import suppress
from threading import Event
from time import monotonic

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.concurrency import run_in_threadpool

from backend.config.settings import settings
from backend.deps import get_landlord_service
from backend.routers.auth import get_current_user
from backend.schemas.landlord import (
    IMAGE_TYPES, LISTING_FACILITIES, MAX_IMAGES, MAX_IMAGE_BYTES, MAX_TOTAL_BYTES,
    LandlordDetail, LandlordForm, LandlordList, LandlordSummary, EquipmentReview, EquipmentReviewForm, EnvironmentAnalysis,
)
from backend.security.csrf import require_trusted_origin
from backend.services.landlord_photo_pipeline import analyze_landlord_listing
from backend.services.landlord_service import LandlordError, LandlordService, require_landlord_enabled

router = APIRouter(prefix="/landlord", tags=["房東專區"])
SAVE_TIMEOUT_SECONDS = 240


def to_http_error(error: LandlordError) -> HTTPException:
    """把 service 的錯誤轉成 HTTP 回應；與 `routers/auth.py` 的作法一致。"""
    return HTTPException(error.status_code, str(error))


def enabled():
    try:
        require_landlord_enabled()
    except LandlordError as error:
        raise to_http_error(error) from error


@router.get("/config")
def config():
    return {
        "enabled": settings.landlord_enabled,
        "environment_enabled": settings.landlord_environment_enabled,
        "nsfw_enabled": settings.landlord_nsfw_enabled,
        "max_images": MAX_IMAGES, "max_image_bytes": MAX_IMAGE_BYTES,
        "max_total_bytes": MAX_TOTAL_BYTES, "image_types": list(IMAGE_TYPES),
        "facilities": LISTING_FACILITIES,
    }


async def parse_form(request: Request):
    try:
        async with request.form(max_files=MAX_IMAGES, max_fields=1, max_part_size=64 * 1024) as data:
            if set(data) - {"payload", "files"} or len(data.getlist("payload")) != 1:
                raise LandlordError("表單內容不完整。")
            form = LandlordForm.model_validate_json(data["payload"])
            uploads, total = [], 0
            for upload in data.getlist("files"):
                if not isinstance(upload, UploadFile):
                    raise LandlordError("照片上傳內容無效。")
                raw = await upload.read(MAX_IMAGE_BYTES + 1)
                total += len(raw)
                if len(raw) > MAX_IMAGE_BYTES or total > MAX_TOTAL_BYTES:
                    raise LandlordError("每張照片最多 5 MB，總大小最多 30 MB。")
                uploads.append((raw, upload.content_type or ""))
            return form, uploads
    except ValidationError as error:
        raise HTTPException(422, "表單欄位無效：" + "；".join(item["msg"] for item in error.errors())) from error
    except LandlordError as error:
        raise to_http_error(error) from error


async def save_request(request, service, user_id, house_id=None):
    """等待同步工作結束再釋放 session；不能靠取消 threadpool 假裝儲存已停止。"""
    deadline = monotonic() + SAVE_TIMEOUT_SECONDS
    stopped = Event()

    def check_request():
        if stopped.is_set() or monotonic() >= deadline:
            raise LandlordError("儲存請求已中斷或逾時，請先查看我的房源確認結果，再重新操作。", 408)

    async def watch_disconnect():
        while True:
            if await request.is_disconnected():
                stopped.set()
                return
            await asyncio.sleep(0.2)

    try:
        form, uploads = await asyncio.wait_for(parse_form(request), timeout=60)
    except TimeoutError as error:
        raise HTTPException(408, "照片接收逾時，請確認網路後重新操作。") from error
    version = request.headers.get("if-match")
    if house_id is not None and not version:
        raise LandlordError("請重新開啟編輯後再儲存，避免重複上傳或覆蓋新資料。", 428)
    if version:
        version = version.strip('"')
    # multipart 已完整讀取後才監看斷線，避免與表單解析競爭 receive。
    if await request.is_disconnected():
        stopped.set()
    watcher = asyncio.create_task(watch_disconnect())
    work = asyncio.create_task(run_in_threadpool(service.save, user_id, form, uploads, house_id,
                                                check_request=check_request, expected_version=version))
    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        stopped.set()
        # 執行緒不能強制終止：等它看到停止旗標並 rollback，再讓 dependency 關閉 session。
        with suppress(LandlordError):
            await work
        raise
    finally:
        watcher.cancel()
        with suppress(asyncio.CancelledError):
            await watcher


@router.get("/listings", response_model=LandlordList, dependencies=[Depends(enabled)])
def my_listings(user=Depends(get_current_user), service: LandlordService = Depends(get_landlord_service)):
    return service.list(user.user_id)


@router.get("/listings/{house_id}", response_model=LandlordDetail, dependencies=[Depends(enabled)])
def my_listing(house_id: int, response: Response, user=Depends(get_current_user), service: LandlordService = Depends(get_landlord_service)):
    response.headers["Cache-Control"] = "no-store"
    try:
        return service.get(user.user_id, house_id)
    except LandlordError as error:
        raise to_http_error(error) from error


@router.post("/listings", response_model=LandlordSummary, status_code=201,
             dependencies=[Depends(enabled), Depends(require_trusted_origin)])
async def create_listing(request: Request, background_tasks: BackgroundTasks, user=Depends(get_current_user), service: LandlordService = Depends(get_landlord_service)):
    try:
        result = await save_request(request, service, user.user_id)
        if (settings.detection_enabled or settings.landlord_environment_enabled) and result.detection_snapshot is not None:
            background_tasks.add_task(analyze_landlord_listing, result.house_id, result.detection_snapshot)
        return result.detail
    except LandlordError as error:
        raise to_http_error(error) from error


@router.put("/listings/{house_id}", response_model=LandlordSummary,
            dependencies=[Depends(enabled), Depends(require_trusted_origin)])
async def edit_listing(house_id: int, request: Request, background_tasks: BackgroundTasks, user=Depends(get_current_user), service: LandlordService = Depends(get_landlord_service)):
    # 在解析圖片前先確認所屬，避免未授權請求佔用圖片處理資源。
    try:
        await run_in_threadpool(service.owned, user.user_id, house_id)
        result = await save_request(request, service, user.user_id, house_id)
        if (settings.detection_enabled or settings.landlord_environment_enabled) and result.detection_snapshot is not None:
            background_tasks.add_task(analyze_landlord_listing, result.house_id, result.detection_snapshot)
        return result.detail
    except LandlordError as error:
        raise to_http_error(error) from error


@router.post("/listings/{house_id}/withdraw", response_model=LandlordSummary,
             dependencies=[Depends(enabled), Depends(require_trusted_origin)])
def withdraw_listing(house_id: int, user=Depends(get_current_user), service: LandlordService = Depends(get_landlord_service)):
    try:
        return service.withdraw(user.user_id, house_id)
    except LandlordError as error:
        raise to_http_error(error) from error


@router.post("/listings/{house_id}/publish", response_model=LandlordSummary,
             dependencies=[Depends(enabled), Depends(require_trusted_origin)])
def publish_listing(house_id: int, user=Depends(get_current_user), service: LandlordService = Depends(get_landlord_service)):
    try:
        return service.publish(user.user_id, house_id)
    except LandlordError as error:
        raise to_http_error(error) from error


@router.get("/listings/{house_id}/equipment-review", response_model=EquipmentReview, dependencies=[Depends(enabled)])
def get_equipment_review(house_id: int, response: Response, user=Depends(get_current_user), service: LandlordService = Depends(get_landlord_service)):
    response.headers["Cache-Control"] = "no-store"
    try:
        return service.equipment_review(user.user_id, house_id)
    except LandlordError as error:
        raise to_http_error(error) from error


@router.put("/listings/{house_id}/equipment-review", response_model=EquipmentReview,
            dependencies=[Depends(enabled), Depends(require_trusted_origin)])
def put_equipment_review(house_id: int, payload: EquipmentReviewForm, user=Depends(get_current_user), service: LandlordService = Depends(get_landlord_service)):
    try:
        return service.save_equipment_review(user.user_id, house_id, payload)
    except LandlordError as error:
        raise to_http_error(error) from error


@router.get("/listings/{house_id}/environment-analysis", response_model=EnvironmentAnalysis, dependencies=[Depends(enabled)])
def get_environment_analysis(house_id: int, response: Response, user=Depends(get_current_user), service: LandlordService = Depends(get_landlord_service)):
    response.headers["Cache-Control"] = "no-store"
    try:
        return service.environment_analysis(user.user_id, house_id)
    except LandlordError as error:
        raise to_http_error(error) from error
