"""管理後台的推廣輪播 API。

規則都在 `backend/services/promo_service.py`；這裡只負責解析請求、把錯誤轉成
HTTP 狀態。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from backend.deps import get_promo_service
from backend.routers.admin_auth import require_permission
from backend.schemas.promo import (
    PromoAdminInfo,
    PromoAdminList,
    PromoCreateForm,
    PromoMoveRequest,
    PromoUpdateRequest,
)
from backend.security.admin_permissions import Perm
from backend.security.csrf import require_trusted_origin
from backend.services.admin_auth_service import AdminPrincipal
from backend.services.promo_service import (
    MAX_IMAGE_BYTES,
    PromoError,
    PromoFields,
    PromoService,
)

router = APIRouter(prefix="/admin/promos", tags=["管理後台"])


def _to_http_error(error: PromoError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=str(error))


def _info(service: PromoService, slide) -> PromoAdminInfo:
    return PromoAdminInfo(
        id=slide.promo_id,
        title=slide.title,
        image_url=service.image_url(slide),
        description=slide.description,
        link_url=slide.link_url,
        sort_order=slide.sort_order,
        enabled=slide.enabled,
        starts_at=slide.starts_at,
        ends_at=slide.ends_at,
        created_at=slide.created_at,
        updated_at=slide.updated_at,
    )


async def _parse_create(request: Request) -> tuple[PromoCreateForm, bytes | None, str | None]:
    async with request.form(max_files=1, max_fields=1, max_part_size=16 * 1024) as data:
        if "payload" not in data or set(data) - {"payload", "image"}:
            raise HTTPException(422, "請提供輪播資料")
        image, content_type = None, None
        if "image" in data:
            upload = data["image"]
            if not isinstance(upload, UploadFile):
                raise HTTPException(422, "圖片上傳內容無效")
            image = await upload.read(MAX_IMAGE_BYTES + 1)
            content_type = upload.content_type or ""
        try:
            form = PromoCreateForm.model_validate_json(data["payload"])
        except ValidationError as error:
            raise HTTPException(
                422, "欄位無效：" + "；".join(item["msg"] for item in error.errors())
            ) from error
        return form, image, content_type


@router.get("", response_model=PromoAdminList)
def list_promos(
    service: PromoService = Depends(get_promo_service),
    _admin: AdminPrincipal = Depends(require_permission(Perm.PROMO_MANAGE)),
) -> PromoAdminList:
    """全部輪播圖（含停用與過期），依排序。"""

    return PromoAdminList(slides=[_info(service, slide) for slide in service.list_all()])


@router.post(
    "",
    response_model=PromoAdminInfo,
    dependencies=[Depends(require_trusted_origin)],
)
async def create_promo(
    request: Request,
    service: PromoService = Depends(get_promo_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.PROMO_MANAGE)),
) -> PromoAdminInfo:
    """新增輪播（multipart：`payload` 為 JSON、`image` 為圖片），排在最後。

    沒附圖片時會去抓 `link_url` 的分享預覽，最多約 10 秒。
    """

    form, image, content_type = await _parse_create(request)
    try:
        # 寫物件儲存與資料庫都是同步 I/O，丟到 threadpool 免得卡住 event loop。
        slide = await run_in_threadpool(
            service.create,
            PromoFields(
                title=form.title,
                description=form.description,
                link_url=form.link_url,
                enabled=form.enabled,
                starts_at=form.starts_at,
                ends_at=form.ends_at,
            ),
            image,
            content_type,
            actor_admin_id=admin.admin_id,
        )
    except PromoError as error:
        raise _to_http_error(error) from error
    return _info(service, slide)


@router.patch(
    "/{promo_id}",
    response_model=PromoAdminInfo,
    dependencies=[Depends(require_trusted_origin)],
)
def update_promo(
    promo_id: int,
    payload: PromoUpdateRequest,
    service: PromoService = Depends(get_promo_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.PROMO_MANAGE)),
) -> PromoAdminInfo:
    """改標題、說明、連結、啟用狀態或刊登期間；圖片要換請刪掉重建。"""

    changes = payload.model_dump(exclude_unset=True)
    # 標題與啟用狀態送 null 視為不改（標題要清空請送空字串）。
    for name in ("title", "enabled"):
        if name in changes and changes[name] is None:
            del changes[name]
    try:
        slide = service.update(promo_id, changes, actor_admin_id=admin.admin_id)
    except PromoError as error:
        raise _to_http_error(error) from error
    return _info(service, slide)


@router.post(
    "/{promo_id}/move",
    response_model=PromoAdminList,
    dependencies=[Depends(require_trusted_origin)],
)
def move_promo(
    promo_id: int,
    payload: PromoMoveRequest,
    service: PromoService = Depends(get_promo_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.PROMO_MANAGE)),
) -> PromoAdminList:
    """往前或往後移一格，回傳新的完整順序。"""

    try:
        slides = service.move(
            promo_id,
            -1 if payload.direction == "up" else 1,
            actor_admin_id=admin.admin_id,
        )
    except PromoError as error:
        raise _to_http_error(error) from error
    return PromoAdminList(slides=[_info(service, slide) for slide in slides])


@router.delete(
    "/{promo_id}",
    status_code=204,
    dependencies=[Depends(require_trusted_origin)],
)
def delete_promo(
    promo_id: int,
    service: PromoService = Depends(get_promo_service),
    admin: AdminPrincipal = Depends(require_permission(Perm.PROMO_MANAGE)),
) -> Response:
    """刪除輪播圖與它的圖片檔。"""

    try:
        service.delete(promo_id, actor_admin_id=admin.admin_id)
    except PromoError as error:
        raise _to_http_error(error) from error
    return Response(status_code=204)
