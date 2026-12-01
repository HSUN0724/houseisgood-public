"""密碼安全工具：產生 Argon2id 雜湊、核對密碼與產生一次性密碼。"""

import secrets

from argon2 import PasswordHasher, Type
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)


# 共用雜湊工具；每次 hash() 都會自動產生隨機 salt。
# 因此同一個密碼，每次產生的雜湊通常不同。
_password_hasher = PasswordHasher(type=Type.ID)


def hash_password(password: str) -> str:
    """
    將原始密碼轉成 Argon2id 雜湊。

    註冊或重設密碼時使用。
    回傳值可以保存到 users.password_hash。
    """
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """
    核對輸入密碼是否符合資料庫中的雜湊。

    正確回傳 True；不符合或雜湊格式無效則回傳 False。
    不記錄、印出或保存原始密碼。
    """
    try:
        # 套件的參數順序是：先雜湊，後原始密碼。
        return _password_hasher.verify(password_hash, password)

    except VerifyMismatchError:
        # 雜湊格式正確，但密碼不符合。
        return False

    except (InvalidHashError, VerificationError):
        # 雜湊損壞或無法驗證。
        # 之後 service 對外仍統一回應登入失敗。
        return False


def needs_rehash(password_hash: str) -> bool:
    """
    檢查既有雜湊是否需要升級。

    之後調整演算法參數時，可在密碼核對成功後，
    使用這次輸入的密碼產生新雜湊並更新資料庫。
    """
    return _password_hasher.check_needs_rehash(password_hash)

# 一次性密碼用的字元集：拿掉容易看錯的 0/O、1/l/I。
_PASSWORD_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"


def generate_password(length: int = 20) -> str:
    """產生一次性密碼（新帳號或重設密碼時使用）。

    用 `secrets` 而非 `random`；產生的字串只回給操作者看一次，資料庫仍只存
    Argon2id 雜湊。
    """

    if length < 12:
        raise ValueError("一次性密碼長度至少 12")
    return "".join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(length))
