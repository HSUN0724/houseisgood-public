"""會員 API 的請求來源檢查。"""

from urllib.parse import urlsplit

from fastapi import HTTPException, Request

from backend.config.settings import settings


def get_origin(url: str) -> tuple[str, str, int] | None:
    """
    取得協定、主機與連接埠，用於精確比較來源。

    不使用 startswith()，避免將類似名稱的惡意網域誤判為可信任。
    """

    try:
        parsed = urlsplit(url)

        if parsed.scheme not in ("http", "https"):
            return None

        if not parsed.hostname:
            return None

        # 網站來源不應包含帳號密碼。
        if parsed.username is not None or parsed.password is not None:
            return None

        # 未指定連接埠時，使用該協定的預設值。
        port = parsed.port
        if port is None:
            port = 443 if parsed.scheme == "https" else 80

        return (
            parsed.scheme,
            parsed.hostname.lower(),
            port,
        )

    except ValueError:
        # 例如網址的連接埠格式不合法。
        return None


def require_trusted_origin(request: Request) -> None:
    """拒絕來自未允許網站的會員操作請求。"""

    origin_header = request.headers.get("origin")

    if origin_header is not None:
        # 有 Origin 時，以它為準。
        # 即使值無效，也不能退回另一個標頭而放行。
        source = get_origin(origin_header)
    else:
        # Referer 可能包含完整路徑，只取網站來源比較。
        referer = request.headers.get("referer")
        source = get_origin(referer) if referer else None

    allowed = {
        get_origin(url)
        for url in settings.auth_allowed_origins
    }

    # 無法辨識來源時，一律拒絕。
    if source is None or source not in allowed:
        raise HTTPException(
            status_code=403,
            detail="請求來源不被允許",
        )