"""AI 租屋助手與對話紀錄。"""

import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.config.settings import settings
from backend.deps import get_assistant_service
from backend.routers.auth import get_current_user
from backend.schemas.assistant import (
    ChatRequest,
    ChatResult,
    ConversationDetail,
    ConversationList,
    MoreCardsResult,
    MoreRequest,
    RelaxRequest,
)
from backend.security import rate_limit
from backend.security.csrf import require_trusted_origin
from backend.services.assistant_service import (
    AssistantError,
    AssistantService,
    AssistantUnavailableError,
)

router = APIRouter(tags=["assistant"])


def _to_http_error(error: AssistantError) -> HTTPException:
    if isinstance(error, AssistantUnavailableError):
        return HTTPException(503, "AI 助手目前無法使用，請稍後再試")
    return HTTPException(error.status_code, str(error))


@router.get("/conversations", response_model=ConversationList)
def list_conversations(
    user=Depends(get_current_user),
    service: AssistantService = Depends(get_assistant_service),
) -> dict:
    return service.list_conversations(user.user_id)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: int,
    user=Depends(get_current_user),
    service: AssistantService = Depends(get_assistant_service),
) -> dict:
    try:
        return service.get_conversation(conversation_id, user.user_id)
    except AssistantError as error:
        raise _to_http_error(error) from error


@router.delete(
    "/conversations/{conversation_id}",
    dependencies=[Depends(require_trusted_origin)],
)
def delete_conversation(
    conversation_id: int,
    user=Depends(get_current_user),
    service: AssistantService = Depends(get_assistant_service),
) -> dict:
    try:
        return service.delete_conversation(conversation_id, user.user_id)
    except AssistantError as error:
        raise _to_http_error(error) from error


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post(
    "/assistant/chat",
    dependencies=[Depends(require_trusted_origin)],
)
def assistant_chat(
    body: ChatRequest,
    user=Depends(get_current_user),
    service: AssistantService = Depends(get_assistant_service),
) -> StreamingResponse:
    rate_limit.check(
        "assistant:chat",
        str(user.user_id),
        settings.assistant_rate_limit,
        settings.assistant_rate_window_seconds,
    )

    def events():
        try:
            for event in service.chat_events(body, user.user_id):
                yield _sse(event)
        except AssistantError as error:
            yield _sse({"type": "error", "detail": str(error)})
        except Exception:  # noqa: BLE001 - 串流中只能回事件，不能拋例外
            yield _sse({"type": "error", "detail": "助手暫時無法回覆，請稍後再試"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        # no-transform：避免 Next dev 代理對 SSE 做 gzip 而整段緩衝。
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/assistant/relax",
    dependencies=[Depends(require_trusted_origin)],
    response_model=ChatResult,
)
def assistant_relax(
    body: RelaxRequest,
    user=Depends(get_current_user),
    service: AssistantService = Depends(get_assistant_service),
) -> dict:
    try:
        return service.relax(body, user.user_id)
    except AssistantError as error:
        raise _to_http_error(error) from error


@router.post(
    "/assistant/more",
    dependencies=[Depends(require_trusted_origin)],
    response_model=MoreCardsResult,
)
def assistant_more(
    body: MoreRequest,
    user=Depends(get_current_user),
    service: AssistantService = Depends(get_assistant_service),
) -> dict:
    try:
        return service.more_cards(body, user.user_id)
    except AssistantError as error:
        raise _to_http_error(error) from error
