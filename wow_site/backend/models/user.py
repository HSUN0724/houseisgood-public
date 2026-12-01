"""會員系統的資料庫模型。"""

from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy.orm import Mapped, mapped_column
from backend.persistence.db.base import Base

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)


class EmailVerification(Base):
    """
    保存註冊流程的 Email 驗證資料。

    流程：
    寄送驗證碼 → 核對驗證碼 → 完成註冊。

    此模型只定義資料結構。
    五分鐘到期、六十秒重寄及嘗試次數等規則，
    之後由 service 負責檢查。
    """

    # 沿用 Base 的設定，完整表名為 wow.email_verifications。
    __tablename__ = "email_verifications"

    # 每次註冊驗證流程的唯一識別碼。
    # default=uuid4：新增資料時，由 Python 產生 UUID。
    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )

    # 一個 Email 保留一筆目前的驗證資料。
    # 重寄時更新原紀錄，讓舊驗證碼失效。
    email: Mapped[str] = mapped_column(
        String(254),
        unique=True,
        nullable=False,
    )

    # 保存驗證碼的安全雜湊，不保存六位數原碼。
    code_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # 綁定發起註冊的瀏覽器流程。
    # 原始隨機憑證放 HttpOnly Cookie，資料庫只存其雜湊。
    # 完成註冊時不能只檢查 Email 是否驗證過。
    flow_token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # 驗證碼到期時間，使用帶時區的日期時間。
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    # 最後寄送時間，用來檢查是否已過六十秒。
    last_sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    # 驗證失敗次數，用來限制猜測驗證碼的次數。
    failed_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    # 尚未驗證時為 NULL；成功驗證後記錄時間。
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # 完成註冊後記錄時間，避免重複使用驗證資格。
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # 紀錄建立時間，由資料庫提供時間。
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

class User(Base):
    """
    會員帳號主檔，對應 wow.users。

    註冊時必須先完成 Email 驗證，才會建立這筆資料。
    密碼只保存雜湊，不保存原始密碼或確認密碼。
    """

    __tablename__ = "users"

    __table_args__ = (
        # 資料庫也限制狀態值，避免寫入未定義的狀態。
        CheckConstraint(
            "status IN ('A', 'I', 'L')",
            name="ck_users_status",
        ),
        CheckConstraint(
            "failed_attempts >= 0",
            name="ck_users_failed_attempts",
        ),
        # 即使寫入端忘了轉小寫，也不能建立大小寫不同的重複帳號。
        Index(
            "users_email_lower_idx",
            func.lower(text("email")),
            unique=True,
        ),
    )

    # PostgreSQL 自動產生的會員編號。
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )

    email: Mapped[str] = mapped_column(
        String(254),
        nullable=False,
    )

    # API 使用 nickname；資料庫依文件命名為 user_name。
    # 之後由 service 負責將 nickname 放入 user_name。
    user_name: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # 自選註冊身分；既有會員與未指定身分的新會員預設為房客。
    is_landlord: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    password_hash: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # 記錄使用的密碼雜湊演算法，方便日後升級。
    password_algo: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'argon2id'"),
    )

    # A：正常；I：停用；L：暫時鎖定。
    status: Mapped[str] = mapped_column(
        String(1),
        nullable=False,
        server_default=text("'A'"),
    )

    # 連續登入失敗次數，與 Email 驗證失敗次數分開計算。
    failed_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    # 登入鎖定的到期時間；沒有鎖定時為 NULL。
    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # 從驗證紀錄帶入實際驗證成功時間。
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    password_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # 尚未登入過時為 NULL。
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # onupdate：透過 SQLAlchemy 更新資料時，自動更新時間。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

class UserSession(Base):
    """
    保存會員的登入紀錄，對應 wow.sessions。

    同一會員可以有多筆紀錄，例如電腦與手機各登入一次。
    資料庫只保存 token 雜湊，不保存可直接使用的原始 token。
    """

    __tablename__ = "sessions"

    __table_args__ = (
        # 方便查詢某會員的所有登入紀錄。
        Index("sessions_user_id_idx", "user_id"),

        # 每個 token 雜湊只能對應一筆登入紀錄。
        Index("sessions_token_hash_idx", "token_hash", unique=True),
    )

    # 每筆登入紀錄自己的編號。
    session_id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )

    # 外鍵：這筆登入紀錄屬於哪一個會員。
    # 刪除會員時，資料庫會一併刪除他的登入紀錄。
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("wow.users.user_id", ondelete="CASCADE"),
        nullable=False,
    )

    # SHA-256 的十六進位結果固定為 64 個字元。
    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # 瀏覽器提供的裝置資訊，僅供紀錄，不作為身分驗證依據。
    user_agent: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # service 依「記住我」決定效期：
    # 一般登入 12 小時，記住我 30 天。
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    # NULL：尚未撤銷。
    # 有時間：已登出，或被系統撤銷。
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

class PasswordResetToken(Base):
    """
    保存一次性重設密碼憑證。

    資料庫只保存 token 雜湊，不保存原始 token。
    到期、是否使用過等規則，之後由 service 檢查。
    """

    __tablename__ = "password_reset_tokens"

    __table_args__ = (
        # 方便查詢會員的重設紀錄，例如重設成功後撤銷其他憑證。
        Index("prt_user_id_idx", "user_id"),

        # 避免相同 token 雜湊對應到多筆紀錄。
        Index("prt_token_hash_idx", "token_hash", unique=True),
    )

    # 重設紀錄的唯一編號，與寄信使用的 token 是不同東西。
    token_id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )

    # 指向需要重設密碼的會員。
    # 會員被刪除時，一併刪除他的重設紀錄。
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("wow.users.user_id", ondelete="CASCADE"),
        nullable=False,
    )

    # 隨機 token 經過 SHA-256 後的十六進位結果。
    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # 建立憑證時，由 service 設定為三十分鐘後到期。
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    # NULL 表示尚未使用；成功重設後記錄使用時間。
    # 是否有效仍需同時檢查 expires_at。
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
