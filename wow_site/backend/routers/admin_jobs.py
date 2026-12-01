"""管理後台的批次任務 API。

這裡只負責「排隊」與「取消」；真正執行的是 worker
（`scripts/admin_job_worker.py`）。因此 API 回應很快，不會因為任務跑很久
而卡住請求或佔住 web 行程。

任務目錄（新增／調整）只有 `admin:manage`（超級管理員）能改，而且只能從
`scripts/` 底下有表頭的批次挑選並填參數，不能寫指令。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.deps import get_admin_job_service
from backend.routers.admin_auth import require_permission
from backend.schemas.admin_jobs import (
    AdminJobDefinitionCreateRequest,
    AdminJobDefinitionDeleted,
    AdminJobDefinitionInfo,
    AdminJobDefinitionUpdateRequest,
    AdminJobDetail,
    AdminJobNotificationCreateRequest,
    AdminJobNotificationSettingsRequest,
    AdminJobNotificationTestRequest,
    AdminJobNotificationUpdateRequest,
    AdminJobsResponse,
    AdminJobRunResponse,
    AdminJobSchedulePreviewRequest,
    AdminJobSchedulePreviewResponse,
    AdminJobScheduleUpdateRequest,
    AdminBatchesResponse,
    AdminJobTriggerRequest,
    AdminJobRunRequest,
)
from backend.security.admin_permissions import Perm
from backend.security.csrf import require_trusted_origin
from backend.services.admin_auth_service import AdminPrincipal
from backend.services.admin_job_errors import (
    AdminJobConflictError,
    AdminJobError,
    AdminJobNotFoundError,
    AdminJobValidationError,
)
from backend.services.admin_job_service import AdminJobService


router = APIRouter(prefix="/admin/jobs", tags=["管理後台"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _to_http_error(error: AdminJobError) -> HTTPException:
    if isinstance(error, AdminJobNotFoundError):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, AdminJobConflictError):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, AdminJobValidationError):
        # 排程組合不合法、腳本不在白名單、逾時超過上限。
        return HTTPException(status_code=422, detail=str(error))
    return HTTPException(status_code=400, detail=str(error))


@router.get("", response_model=AdminJobsResponse)
def list_jobs(
    service: AdminJobService = Depends(get_admin_job_service),
    _admin: AdminPrincipal = Depends(require_permission(Perm.JOB_VIEW)),
) -> AdminJobsResponse:
    """任務目錄、排程、最近 20 筆紀錄與 worker 心跳。"""

    return service.overview()


@router.get("/batches", response_model=AdminBatchesResponse)
def list_batches(
    service: AdminJobService = Depends(get_admin_job_service),
    _admin: AdminPrincipal = Depends(require_permission(Perm.JOB_VIEW)),
) -> AdminBatchesResponse:
    """`scripts/` 裡帶表頭的批次與參數（新增任務表單用）。"""

    return service.list_batches()


@router.post(
    "/definitions",
    response_model=AdminJobDefinitionInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def create_definition(
    payload: AdminJobDefinitionCreateRequest,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.ADMIN_MANAGE)),
) -> AdminJobDefinitionInfo:
    """新增任務；模組必須在 `scripts/` 內且有表頭。"""

    try:
        return service.create_definition(
            script=payload.script,
            params=payload.params,
            label=payload.label,
            description=payload.description,
            estimated_seconds=payload.estimated_seconds,
            timeout_seconds=payload.timeout_seconds,
            default_every_minutes=payload.default_every_minutes,
            admin_id=admin.admin_id,
            ip=_client_ip(request),
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error


@router.patch(
    "/definitions/{key}",
    response_model=AdminJobDefinitionInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def update_definition(
    key: int,
    payload: AdminJobDefinitionUpdateRequest,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.ADMIN_MANAGE)),
) -> AdminJobDefinitionInfo:
    """調整參數、名稱、說明、逾時、預設間隔與啟停（模組不可改）。"""

    try:
        return service.update_definition(
            key,
            params=payload.params,
            label=payload.label,
            description=payload.description,
            timeout_seconds=payload.timeout_seconds,
            default_every_minutes=payload.default_every_minutes,
            enabled=payload.enabled,
            admin_id=admin.admin_id,
            ip=_client_ip(request),
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error


@router.put(
    "/definitions/{key}/trigger",
    response_model=AdminJobDefinitionInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def set_definition_trigger(
    key: int,
    payload: AdminJobTriggerRequest,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.ADMIN_MANAGE)),
) -> AdminJobDefinitionInfo:
    """設定或清除這個任務的前置（最多一個）。"""

    try:
        return service.set_trigger(
            key,
            source=payload.key,
            condition=payload.condition,
            admin_id=admin.admin_id,
            ip=_client_ip(request),
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error


@router.post(
    "/definitions/{key}/notifications",
    response_model=AdminJobDefinitionInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def add_notification(
    key: int,
    payload: AdminJobNotificationCreateRequest,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
) -> AdminJobDefinitionInfo:
    """新增失敗通知收件人（每個任務各自一份）。"""

    try:
        return service.add_notification(
            key,
            email=str(payload.email),
            admin_id=admin.admin_id,
            ip=_client_ip(request),
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error


@router.patch(
    "/definitions/{key}/notifications",
    response_model=AdminJobDefinitionInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def update_notification_settings(
    key: int,
    payload: AdminJobNotificationSettingsRequest,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
) -> AdminJobDefinitionInfo:
    """設定這個任務的通知冷卻分鐘數（null = 跟隨全域）。"""

    try:
        return service.update_notification_settings(
            key,
            alert_cooldown_minutes=payload.alert_cooldown_minutes,
            admin_id=admin.admin_id,
            ip=_client_ip(request),
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error


@router.post(
    "/definitions/{key}/notifications/test",
    response_model=AdminJobDefinitionDeleted,
    dependencies=[Depends(require_trusted_origin)],
)
def test_notification(
    key: int,
    payload: AdminJobNotificationTestRequest,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
) -> AdminJobDefinitionDeleted:
    """寄一封測試信到清單上的某個信箱（不經過任務執行）。"""

    try:
        service.send_test_notification(
            key,
            email=str(payload.email),
            admin_id=admin.admin_id,
            ip=_client_ip(request),
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error

    return AdminJobDefinitionDeleted(message="測試信已寄出")


@router.patch(
    "/definitions/{key}/notifications/{email}",
    response_model=AdminJobDefinitionInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def update_notification(
    key: int,
    email: str,
    payload: AdminJobNotificationUpdateRequest,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
) -> AdminJobDefinitionInfo:
    """啟用／停用某個收件人。"""

    try:
        return service.set_notification_enabled(
            key,
            email=email,
            enabled=payload.enabled,
            admin_id=admin.admin_id,
            ip=_client_ip(request),
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error


@router.delete(
    "/definitions/{key}/notifications/{email}",
    response_model=AdminJobDefinitionInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def delete_notification(
    key: int,
    email: str,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
) -> AdminJobDefinitionInfo:
    """移除收件人。"""

    try:
        return service.remove_notification(
            key, email=email, admin_id=admin.admin_id, ip=_client_ip(request)
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error


@router.delete(
    "/definitions/{key}",
    response_model=AdminJobDefinitionDeleted,
    dependencies=[Depends(require_trusted_origin)],
)
def delete_definition(
    key: int,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.ADMIN_MANAGE)),
) -> AdminJobDefinitionDeleted:
    """刪除任務；排程一併刪除，歷史執行紀錄保留。"""

    try:
        service.delete_definition(key, admin_id=admin.admin_id, ip=_client_ip(request))
    except AdminJobError as error:
        raise _to_http_error(error) from error

    return AdminJobDefinitionDeleted(message="已刪除")


@router.post(
    "/schedule-preview",
    response_model=AdminJobSchedulePreviewResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def preview_schedule(
    payload: AdminJobSchedulePreviewRequest,
    service: AdminJobService = Depends(get_admin_job_service),
    _admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
) -> AdminJobSchedulePreviewResponse:
    """算出接下來幾次的執行時間（存檔前預覽，不寫資料庫）。"""

    return service.preview_schedule(
        kind=payload.kind,
        every_minutes=payload.every_minutes,
        recurrence=(
            payload.recurrence.model_dump() if payload.recurrence else None
        ),
        count=payload.count,
    )


@router.patch(
    "/schedules/{key}",
    response_model=AdminJobDefinitionInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def update_schedule(
    key: int,
    payload: AdminJobScheduleUpdateRequest,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
) -> AdminJobDefinitionInfo:
    """設定排程；啟用後立刻算出下一次執行時間。"""

    try:
        return service.update_schedule(
            key,
            enabled=payload.enabled,
            kind=payload.kind,
            every_minutes=payload.every_minutes,
            recurrence=(
                payload.recurrence.model_dump() if payload.recurrence else None
            ),
            admin_id=admin.admin_id,
            ip=_client_ip(request),
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error


@router.get("/{job_id}", response_model=AdminJobDetail)
def get_job(
    job_id: int,
    service: AdminJobService = Depends(get_admin_job_service),
    _admin: AdminPrincipal = Depends(require_permission(Perm.JOB_VIEW)),
) -> AdminJobDetail:
    """單筆任務，含輸出尾端。"""

    try:
        return service.detail(job_id)
    except AdminJobError as error:
        raise _to_http_error(error) from error


@router.post(
    "/{key}/run",
    response_model=AdminJobRunResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def run_job(
    key: int,
    request: Request,
    payload: AdminJobRunRequest | None = None,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
) -> AdminJobRunResponse:
    """把任務排入佇列；`params` 只覆寫這一次，沒有在線的 worker 時直接拒絕。"""

    try:
        job = service.request_run(
            key,
            admin_id=admin.admin_id,
            params=payload.params if payload else None,
            ip=_client_ip(request),
        )
    except AdminJobError as error:
        raise _to_http_error(error) from error

    return AdminJobRunResponse(message="已排入佇列，等待 worker 執行", job=job)


@router.post(
    "/{job_id}/cancel",
    response_model=AdminJobRunResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def cancel_job(
    job_id: int,
    request: Request,
    service: AdminJobService = Depends(get_admin_job_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.JOB_RUN)),
) -> AdminJobRunResponse:
    """取消任務；執行中的任務會在 worker 下一輪檢查時被終止。"""

    try:
        job = service.cancel(job_id, admin_id=admin.admin_id, ip=_client_ip(request))
    except AdminJobError as error:
        raise _to_http_error(error) from error

    message = "已取消" if job.status == "cancelled" else "已送出取消請求"
    return AdminJobRunResponse(message=message, job=job)
