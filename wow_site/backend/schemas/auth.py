from typing import Self

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


class RegisterRequest(BaseModel):
    """
    定義前端「完成註冊」時送來的資料格式。

    負責：
    1. 檢查必填欄位與資料格式。
    2. 整理暱稱與 Email。
    3. 檢查密碼規則、確認密碼及同意條款。

    此處不查詢資料庫，因此無法判斷：
    - Email 是否已被註冊。
    - Email 是否已通過驗證碼驗證。
    這些檢查之後由 service 處理。
    """

    # 欄位名稱配合前端約定的 JSON key。
    # 沒有設定預設值的欄位，都是必填。
    nickname: str = Field(min_length=1, max_length=30)

    # EmailStr 只檢查 Email 格式，不會寄信或確認信箱是否存在。
    email: EmailStr = Field(max_length=254)

    # 長度由 Field 檢查；必須包含英文字母與數字的規則在下方檢查。
    password: str = Field(min_length=8)

    # 確認密碼只用來比對，不需要存進資料庫。
    confirm_password: str

    # 前端必須傳入 true，代表使用者同意條款。
    agree_terms: bool

    # 相容舊版註冊請求；必須是 JSON true/false，不接受字串或數字。
    is_landlord: bool = Field(default=False, strict=True)

    @field_validator("nickname", mode="before")
    @classmethod
    def clean_nickname(cls, value: object) -> object:
        """先去除暱稱前後空白，再讓 Pydantic 檢查型別與長度。"""

        # mode="before" 會收到尚未驗證的原始資料，
        # 所以必須先確認是字串，才能呼叫 strip()。
        if isinstance(value, str):
            return value.strip()

        # 非字串交回 Pydantic，讓它依 nickname 的型別規則處理。
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """Email 通過格式檢查後，統一轉為小寫。"""

        # 配合專案的 Email 不分大小寫政策。
        # 資料庫之後也要加上唯一限制，才能避免重複帳號。
        return value.lower()

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        """檢查密碼是否同時包含至少一個英文字母與一個數字。"""

        # any()：只要其中一個字元符合條件，就回傳 True。
        has_letter = any(
            character in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
            for character in value
        )
        has_number = any(character in "0123456789" for character in value)

        # 缺少英文字母或數字，任一情況都不符合規則。
        if not has_letter or not has_number:
            raise ValueError("密碼必須包含英文字母與數字")

        # 驗證通過後回傳原值，不修改使用者的密碼。
        return value

    @field_validator("agree_terms")
    @classmethod
    def check_agree_terms(cls, value: bool) -> bool:
        """檢查使用者是否同意服務條款與隱私權政策。"""

        if not value:
            raise ValueError("請同意服務條款與隱私權政策")

        return value

    @model_validator(mode="after")
    def check_password_match(self) -> Self:
        """各欄位驗證通過後，再比較密碼與確認密碼。"""

        # 這項規則需要讀取兩個欄位，因此使用 model_validator。
        if self.password != self.confirm_password:
            raise ValueError("兩次輸入的密碼不一致")

        # model_validator 的 after 模式需回傳驗證後的物件。
        return self


class SendRegisterCodeRequest(BaseModel):
    """
    寄送註冊驗證碼的請求格式。

    此處只驗證 Email 格式。
    是否已註冊、是否達到重寄間隔，之後由 service 檢查。
    """

    email: EmailStr = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """統一轉為小寫，與註冊時的 Email 處理方式一致。"""
        return value.lower()


class VerifyRegisterCodeRequest(SendRegisterCodeRequest):
    """
    驗證註冊驗證碼的請求格式。

    繼承 SendRegisterCodeRequest，
    所以也具有 email 欄位與轉小寫的驗證規則。
    """

    # 驗證碼使用字串，才能保留 "012345" 開頭的零。
    # 限定長度為六位，且每一位都必須是 0～9。
    code: str = Field(
        min_length=6,
        max_length=6,
        pattern=r"^[0-9]{6}$",
    )

class LoginRequest(BaseModel):
    """
    登入請求格式，配合前端約定：
    email、password、remember_me。

    此處只檢查輸入；帳號、密碼與鎖定狀態由 service 核對。
    """

    email: EmailStr = Field(max_length=254)

    # 依 docs/design/login.md：必填，至少八個字元。
    password: str = Field(min_length=8) 

    # 未傳入時，預設不延長登入效期。
    remember_me: bool = False

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """與註冊相同，Email 統一轉為小寫。"""
        return value.lower()

class ForgotPasswordRequest(BaseModel):
    """
    忘記密碼請求。

    只檢查 Email 格式。
    不論帳號是否存在，API 都應回傳相同訊息，
    避免被利用來查詢哪些 Email 已經註冊。
    """

    email: EmailStr = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """與註冊、登入相同，Email 統一轉小寫。"""
        return value.lower()


class ResetPasswordRequest(BaseModel):
    """
    重設密碼請求。

    此處檢查格式與密碼規則；
    token 是否存在、過期或使用過，由 service 檢查。
    """

    token: str = Field(min_length=1)

    # 依文件：至少八字，並包含英文字母與數字。
    new_password: str = Field(min_length=8)
    confirm_password: str

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, value: str) -> str:
        """檢查新密碼同時包含英文字母與數字。"""

        has_letter = any(
            character in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
            for character in value
        )
        has_number = any(character in "0123456789" for character in value)

        if not has_letter or not has_number:
            raise ValueError("密碼必須包含英文字母與數字")

        return value

    @model_validator(mode="after")
    def check_password_match(self) -> Self:
        """兩次輸入的新密碼必須一致。"""

        if self.new_password != self.confirm_password:
            raise ValueError("兩次輸入的密碼不一致")

        return self
