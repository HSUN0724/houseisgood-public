"""會員註冊 API：接收資料、呼叫 service、管理流程 Cookie。"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from backend.config.settings import settings
from backend.deps import get_auth_service
from backend.persistence.mail.base import MailDeliveryError
from backend.schemas.auth import (
    RegisterRequest,
    SendRegisterCodeRequest,
    VerifyRegisterCodeRequest,
    LoginRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,   
)
from backend.services.auth_errors import (
    AuthError,
    EmailAlreadyRegisteredError,
    VerificationResendTooSoonError,
    InvalidCredentialsError,
    AccountUnavailableError,
    NotAuthenticatedError,
    InvalidPasswordResetTokenError,
)
from backend.services.auth_service import AuthService
from backend.security.csrf import require_trusted_origin


router = APIRouter(tags=["會員驗證"])

# 這是註冊流程憑證，不是會員登入憑證。
FLOW_COOKIE_NAME = "wow_register_flow"

# Cookie 只需提供給三支註冊 API。
FLOW_COOKIE_PATH = "/api/register"


def to_http_error(error: AuthError | MailDeliveryError) -> HTTPException:
    """把 service 的錯誤轉成 HTTP 回應，不回傳底層連線資訊。"""

    if isinstance(error, EmailAlreadyRegisteredError):
        return HTTPException(
            status_code=409,
            detail="此電子郵件已被使用",
        )

    if isinstance(error, VerificationResendTooSoonError):
        return HTTPException(
            status_code=429,
            detail=str(error),
            headers={
                "Retry-After": str(error.retry_after_seconds),
            },
        )

    if isinstance(error, MailDeliveryError):
        return HTTPException(
            status_code=503,
            detail="郵件服務暫時無法使用，請稍後再試",
        )

    if isinstance(error, InvalidCredentialsError):
        return HTTPException(
            status_code=401,
            detail="電子郵件或密碼不正確",
        )

    if isinstance(error, AccountUnavailableError):
        return HTTPException(
            status_code=403,
            detail=str(error),
        )   

    # 401 表示目前沒有有效的登入資格。
    if isinstance(error, NotAuthenticatedError):
        return HTTPException(
            status_code=401,
            detail=str(error),
        )

    if isinstance(error, InvalidPasswordResetTokenError):
        # 不透露 token 是不存在、過期，還是已使用。
        return HTTPException(
            status_code=400,
            detail="重設連結無效或已過期，請重新申請",
        )

    # 其他已定義的會員業務錯誤，例如驗證碼錯誤或過期。
    return HTTPException(
        status_code=400,
        detail=str(error),
    )


@router.post(
    "/register/send-code",
    dependencies=[Depends(require_trusted_origin)],
)
def send_register_code(
    payload: SendRegisterCodeRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
):
    """寄出驗證碼，成功後設定註冊流程 Cookie。"""

    try:
        result = service.send_registration_code(
            email=str(payload.email),
        )
    except (AuthError, MailDeliveryError) as error:
        raise to_http_error(error) from error

    response.set_cookie(
        key=FLOW_COOKIE_NAME,
        value=result.flow_token,
        max_age=result.expires_in_seconds,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path=FLOW_COOKIE_PATH,
    )

    # 不把驗證碼、流程憑證或其雜湊放進 JSON 回應。
    return {
        "success": True,
        "message": "已發送驗證碼",
    }


@router.post(
    "/register/verify-code",
    dependencies=[Depends(require_trusted_origin)],
)
def verify_register_code(
    payload: VerifyRegisterCodeRequest,
    request: Request,
    service: AuthService = Depends(get_auth_service),
):
    """從 JSON 取得驗證碼，從 Cookie 取得流程憑證。"""

    flow_token = request.cookies.get(FLOW_COOKIE_NAME, "")

    try:
        service.verify_registration_code(
            email=str(payload.email),
            code=payload.code,
            flow_token=flow_token,
        )
    except AuthError as error:
        raise to_http_error(error) from error

    return {
        "success": True,
        "message": "驗證成功",
    }


@router.post(
    "/register",
    dependencies=[Depends(require_trusted_origin)],
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
):
    """確認驗證資格，建立會員，成功後清除流程 Cookie。"""

    flow_token = request.cookies.get(FLOW_COOKIE_NAME, "")

    try:
        service.register(
            nickname=payload.nickname,
            email=str(payload.email),
            password=payload.password,
            flow_token=flow_token,
            is_landlord=payload.is_landlord,
        )
    except AuthError as error:
        raise to_http_error(error) from error

    # 刪除 Cookie 時，名稱與 path 必須和設定時一致。
    response.delete_cookie(
        key=FLOW_COOKIE_NAME,
        path=FLOW_COOKIE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="lax",
    )

    return {
        "success": True,
        "message": "註冊成功",
    }

@router.post(
    "/login",
    dependencies=[Depends(require_trusted_origin)],)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
):
    """核對帳密，成功後設定會員登入 Cookie。"""

    try:
        result = service.login(
            email=str(payload.email),
            password=payload.password,
            remember_me=payload.remember_me,
            user_agent=request.headers.get("user-agent"),
        )
    except AuthError as error:
        raise to_http_error(error) from error

    # 與註冊流程 Cookie 不同，這是會員登入憑證。
    # Path=/ 讓其他會員 API 也能收到。
    response.set_cookie(
        key="wow_session",
        value=result.session_token,
        max_age=result.expires_in_seconds,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path="/",
    )

    # 回應欄位配合你們圖片中的約定。
    # 不回傳密碼雜湊或原始 session token。
    return {
        "success": True,
        "message": "登入成功",
        "user": {
            "id": result.user_id,
            "nickname": result.nickname,
            "email": result.email,
            "is_landlord": result.is_landlord,
        },
    }

def get_current_user(
    request: Request,
    service: AuthService = Depends(get_auth_service),
):
    """
    共用的登入驗證依賴。

    之後其他需要登入的 API，也可以透過 Depends 使用它，
    不必每支 API 重複讀取 Cookie、核對登入紀錄。
    """

    session_token = request.cookies.get("wow_session", "")

    try:
        return service.get_current_user(session_token)
    except AuthError as error:
        raise to_http_error(error) from error


@router.get("/me")
def me(current_user=Depends(get_current_user)):
    """回傳目前登入會員的公開資料。"""

    return {
        "success": True,
        "user": {
            "id": current_user.user_id,
            "nickname": current_user.nickname,
            "email": current_user.email,
            "is_landlord": current_user.is_landlord,
        },
    }

@router.post(
    "/logout",
    dependencies=[Depends(require_trusted_origin)],
)
def logout(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
):
    """先撤銷登入紀錄，成功後清除瀏覽器 Cookie。"""

    session_token = request.cookies.get("wow_session", "")
    service.logout(session_token)

    # 名稱與 path 必須和登入時設定的 Cookie 相同。
    response.delete_cookie(
        key="wow_session",
        path="/",
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="lax",
    )

    return {
        "success": True,
        "message": "登出成功",
    }

@router.post(
    "/forgot-password",
    dependencies=[Depends(require_trusted_origin)],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    service: AuthService = Depends(get_auth_service),
):
    """
    申請重設密碼。

    不論 Email 是否存在，都使用相同的成功回應，
    避免透過 API 查詢哪些信箱已註冊。
    """

    try:
        service.forgot_password(email=str(payload.email))
    except MailDeliveryError:
        # 郵件失敗時也不對外揭露帳號是否存在。
        # service 已回滾本次憑證，使用者可稍後重新申請。
        # 後續需加入不含帳密或 token 的內部錯誤日誌。
        pass

    return {
        "success": True,
        "message": "若此電子郵件存在，我們已寄出重設連結",
    }


@router.post(
    "/reset-password",
    dependencies=[Depends(require_trusted_origin)],
)
def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
):
    """核對一次性憑證並更新密碼，成功後清除本瀏覽器登入 Cookie。"""

    try:
        service.reset_password(
            token=payload.token,
            new_password=payload.new_password,
        )
    except AuthError as error:
        raise to_http_error(error) from error

    # service 已撤銷該會員所有 session。
    # 同時清除本瀏覽器的登入憑證，讓使用者重新登入。
    response.delete_cookie(
        key="wow_session",
        path="/",
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="lax",
    )

    return {
        "success": True,
        "message": "密碼更新成功",
    }
