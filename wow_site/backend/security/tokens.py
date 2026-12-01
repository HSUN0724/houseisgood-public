"""驗證碼、隨機憑證與雜湊工具，不負責資料庫或寄信。"""

import hashlib
import hmac
import secrets


def generate_verification_code() -> str:
    """產生六位數驗證碼，保留開頭的零。"""

    # 使用適合安全用途的 secrets，不使用一般 random。
    number = secrets.randbelow(1_000_000)
    return f"{number:06d}"


def generate_token() -> str:
    """產生用於登入、重設密碼或註冊流程的隨機憑證。"""

    # 使用 32 bytes 隨機資料，轉成適合 Cookie 與網址的字串。
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """將高隨機性的 token 轉成 SHA-256 十六進位雜湊。"""

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_verification_code(
    email: str,
    code: str,
    secret_key: str,
) -> str:
    """
    使用 HMAC-SHA256 保護六位數驗證碼，並綁定 Email。

    六位數只有一百萬種組合，不能只做一般 SHA-256。
    HMAC 加入資料庫以外保存的伺服器密鑰，
    降低只有資料庫外洩時被離線猜出驗證碼的風險。
    """

    if not secret_key:
        raise ValueError("驗證碼密鑰不可為空")

    # 固定用途與 Email，避免不同用途共用同一份雜湊輸入。
    message = f"register-email:{email.lower()}:{code}"

    return hmac.new(
        key=secret_key.encode("utf-8"),
        msg=message.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()


def verify_verification_code(
    email: str,
    code: str,
    stored_hash: str,
    secret_key: str,
) -> bool:
    """核對使用者輸入的驗證碼與資料庫中的雜湊。"""

    candidate_hash = hash_verification_code(email, code, secret_key)

    # 使用專門的比較函式，降低比較時間洩漏資訊的風險。
    return hmac.compare_digest(candidate_hash, stored_hash)