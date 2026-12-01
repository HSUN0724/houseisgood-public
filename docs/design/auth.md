# 使用者驗證：資料模型與會話管理

> 狀態：**後端已實作**。實作檔案：`backend/models/user.py`、`backend/routers/auth.py`、
> `backend/services/auth_service.py`、`backend/security/`、
> `backend/repositories/{user,session,email_verification,password_reset}_repository.py`，
> migration 為 `alembic/versions/20261019_01_create_auth_tables.py`。
> 介面規劃與前端現況見 [`login.md`](./login.md)；線框圖見
> [`wireframes/login.md`](./wireframes/login.md)。

## 1. 概觀

- **登入識別**：Email。
- **資料庫**：PostgreSQL `wow` schema（`wow.users`、`wow.sessions`…）。
- **會話**：**server-side session，資料放 DB**；cookie 只放不透明 token。
- **範圍**：註冊、登入、登出、忘記/重設密碼、目前使用者。
- **註冊身分**：註冊頁不提供房客／房東選項，請求省略 `is_landlord` 時預設為 `false`（房客）。後端保留布林欄位與 API 相容性，既有房東帳號身分不變；自選身分不代表管理權限或房屋所有權驗證。
- **登入顯示**：`/api/login` 與 `/api/me` 回傳 `nickname` 及 `is_landlord`，導覽列顯示暱稱。
- **欄位部署**：新增 migration `20261101_02_add_user_is_landlord.py`，既有會員預設為房客。已接續 `20261102_07` 並於 2026-11-02 套用至共用資料庫，版本為 `20261101_02`。版本執行順序依 `down_revision`，不依檔名日期；之後的 migration 請接續此版本。

## 2. 資料表

### 2.1 `users`（帳號主檔）

```sql
CREATE TABLE users (
    user_id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email               VARCHAR(254) NOT NULL,                  -- 登入識別（存小寫）
    user_name           VARCHAR(30) NOT NULL,                   -- 顯示名稱
    is_landlord         BOOLEAN NOT NULL DEFAULT FALSE,        -- 自選房東身分；預設房客
    password_hash       TEXT NOT NULL,                          -- argon2id / bcrypt
    password_algo       VARCHAR(20) NOT NULL DEFAULT 'argon2id',
    status              VARCHAR(1) NOT NULL DEFAULT 'A'
                        CHECK (status IN ('A','I','L')),        -- Active / Inactive / Locked
    failed_attempts     INT NOT NULL DEFAULT 0,
    locked_until        TIMESTAMPTZ,
    email_verified_at   TIMESTAMPTZ,
    password_changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_at       TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_email_lower_idx ON users (lower(email));
```

> Email 不用 `citext`：改存小寫，並以 `UNIQUE (lower(email))` 運算式索引保證不分大小寫唯一。

### 2.2 `sessions`（登入狀態 / 記住我）

```sql
CREATE TABLE sessions (
    session_id  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    token_hash  TEXT NOT NULL,               -- 只存雜湊，不存原始 token
    user_agent  TEXT,
    ip          INET,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    revoked_at  TIMESTAMPTZ
);
CREATE INDEX sessions_user_id_idx ON sessions (user_id);
CREATE UNIQUE INDEX sessions_token_hash_idx ON sessions (token_hash);
```

### 2.3 `password_reset_tokens`（忘記/重設密碼）

```sql
CREATE TABLE password_reset_tokens (
    token_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at    TIMESTAMPTZ
);
CREATE INDEX prt_user_id_idx ON password_reset_tokens (user_id);
```

### 2.4 設計理由

- `user_id` 為 PK；`email` 以 `UNIQUE (lower(email))` 保證不分大小寫唯一，避免重複帳號。
- `password_hash` 用 `TEXT`（argon2id ≈ 97 字元、bcrypt 60 字元），並記 `password_algo` 以便日後換演算法。
- `status` 加 CHECK；`failed_attempts` + `locked_until` 支援鎖定。
- 一律 `timestamptz`；`created_at`/`updated_at`/`last_login_at` 供稽核。
- token（session、reset）**只存雜湊**，DB 外洩無法直接冒用。

### 2.5 實作對照（規劃 → 實際）

| 項目 | 本文件規劃 | 實作 |
|---|---|---|
| 資料庫 | 待切換 PostgreSQL | `wow` schema（`wow.users` 等） |
| 註冊驗證碼 | 未列入 | 另有 `wow.email_verifications`：`code_hash`（HMAC-SHA256，綁定 email）、`flow_token_hash`、`last_sent_at`、`failed_attempts`、`verified_at`、`consumed_at`、`expires_at` |
| 驗證碼雜湊 | — | 六位數只有一百萬種組合，因此用 **HMAC**（密鑰 `AUTH_CODE_SECRET`，不存 DB），不用裸 SHA-256 |
| session / reset token | 只存雜湊 | `secrets.token_urlsafe(32)` → 只存 SHA-256（`hash_token()`） |
| CSRF | double-submit cookie | **改為 Origin／Referer 白名單比對**（`backend/security/csrf.py`），比對 scheme／host／port 完整 tuple |
| 速率限制 | 來源 IP 限流 | **未做 IP 限流**；目前靠「驗證碼 60 秒重寄間隔」與「登入失敗 5 次鎖 15 分鐘」 |
| 註冊後 | 未定 | 建帳號後**不自動登入**，需再呼叫 `/api/login`（前端會自動補一次） |
| 端點前綴 | `/api/auth/*` | **`/api/*`**（`/api/login`、`/api/register`…） |

## 3. 會話管理

### 3.1 為何用 server-side session（放 DB）

FastAPI 沒有內建 session。三種做法的取捨：

| 做法 | 儲存 | 可撤銷 | 採用 |
|---|---|---|---|
| JWT（stateless） | 不存（token 自帶簽章） | 難（需黑名單） | ✗ |
| Starlette `SessionMiddleware` | 存在 **cookie**（簽章、未加密） | 不可 | ✗ |
| **Server-side session（DB）** | **DB**（cookie 只放不透明 token） | **可以** | ✓ |

採用 server-side session 的理由：可撤銷（登出、改密碼後踢掉其他裝置）、可列管裝置、
「記住我」只是延長到期；cookie 不落地任何敏感資料。

### 3.2 流程

1. **登入**：驗證密碼 → 產生 256-bit 隨機 token（`secrets.token_urlsafe(32)`）→
   `sessions` 存其 **SHA-256 雜湊**、`user_id`、`expires_at` → 回 `Set-Cookie`。
2. **驗證（每請求）**：`Depends(get_current_user)` 讀 cookie → 雜湊 →
   查 `sessions`（`revoked_at IS NULL AND expires_at > now()`）→ 載入 `users`。
3. **登出**：`sessions.revoked_at = now()` + 清 cookie。
4. **改密碼 / 重設密碼**：更新 `password_hash`、`password_changed_at`，並撤銷該使用者
   其他 session（可保留當前）。
5. **記住我**：登入時帶旗標 → 使用較長效期（見 §3.4）。

### 3.3 Cookie 屬性

```
Set-Cookie: wow_session=<opaque-token>;
            HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=<秒數>
```

- **HttpOnly**：JS 讀不到，降低 XSS 竊取。
- **Secure**：僅 HTTPS 傳送。
- **SameSite=Lax**：同站請求＋跨站最上層 GET 導覽會帶 cookie；跨站 POST 不帶
  （擋掉多數 CSRF），且從外部連結進來仍保持登入。Strict 更安全但體驗較差；
  None 僅在確需跨站 cookie 時使用（且必須 Secure）。
- **Path=/**：全站。
- cookie 名稱建議 `wow_session`。

### 3.4 效期（預設，可調）

| 情境 | 效期 |
|---|---|
| 一般登入 | 12 小時 |
| 勾選「記住我」 | 30 天 |
| 重設密碼 token | 30 分鐘（用過即失效） |

可選：**滑動延長**（活動時更新 `expires_at`）。

### 3.5 CSRF

- `SameSite=Lax` 為第一層防護。
- **實作為來源白名單**（`backend/security/csrf.py` 的 `require_trusted_origin`）：所有
  會員 `POST` 端點都掛這個依賴，比對 `Origin`（缺少時退回 `Referer`）的
  scheme／host／port，必須完全等於 `AUTH_ALLOWED_ORIGINS` 其中一項，否則回 `403`。
  - 不用 `startswith` 比字串：`https://example.com.evil.tld` 會被判為不同來源。
  - 不採用 double-submit cookie，因為本專案前端與 API 同源（Next `rewrites` 代理），
    白名單比對已足以擋掉跨站表單；日後前後端分離時，只要把前端網域加進白名單即可。

## 4. 密碼雜湊與政策

- 演算法：**argon2id**（`argon2-cffi`）或 bcrypt（`passlib[bcrypt]`）。
- 只存雜湊，`password_algo` 記錄演算法以利日後遷移。
- 政策：最少 8 字元、需含英數；登入、重設、註冊皆套用。
- 忘記密碼一律回相同訊息，避免帳號列舉。

## 5. 鎖定與速率限制

- 登入失敗：`failed_attempts += 1`；達門檻（例如 5 次）→ `locked_until = now() + 15 分鐘`、
  `status='L'`。
- 成功登入：歸零 `failed_attempts`、清 `locked_until`、更新 `last_login_at`。
- 另對來源 IP 做速率限制（middleware 或反向代理層）。

## 6. 分層與請求流程（登入）

下圖對應本專案的分層（`routers → services → repositories → db`），並標出
`schemas`（HTTP 邊界）與 `models`（ORM）的位置。以下皆為**已實作**的檔案；
`deps.py`、`persistence/db/` 沿用既有結構。

### 6.1 分層（ASCII）

```
┌───────────────────────────────────────────────────────────────┐
│ 前端 (Next.js)                                                 │
│   登入頁 ──POST /api/login {email,password,remember}──▶    │
│   （next.config rewrites 把 /api 代理到後端）                   │
└───────────────────────────────────────────────────────────────┘
                         │ HTTP(JSON) + Set-Cookie(wow_session)
                         ▼
┌───────────────────────────────────────────────────────────────┐
│ routers/auth.py                                                  │
│   login(payload: LoginRequest) ── Depends ──▶ get_auth_service │
└───────────────────────────────────────────────────────────────┘
   ▲ schemas/auth.py：LoginRequest（入）／回應為 dict（出）
                         ▼
┌───────────────────────────────────────────────────────────────┐
│ deps.py                                                        │
│   get_session()      → Session（每請求一個，threadpool）        │
│   get_auth_service() → AuthService(UserRepository,             │
│                        SessionRepository, SqlAlchemyUnitOfWork)│
└───────────────────────────────────────────────────────────────┘
                         ▼
┌───────────────────────────────────────────────────────────────┐
│ services/auth_service.py         AuthService.login()           │
│   @Transactional()                                             │
│   ├─ UserRepository.get_by_email(email) → User                 │
│   ├─ 驗證密碼（argon2）＋ 失敗計數 / 鎖定                       │
│   └─ SessionRepository.create(token_hash, expires_at)          │
└───────────────────────────────────────────────────────────────┘
                         ▼
┌───────────────────────────────────────────────────────────────┐
│ repositories/            UserRepository / SessionRepository        │
│   （只做資料存取，接收顯式傳入的 Session）                      │
└───────────────────────────────────────────────────────────────┘
                         ▼
┌───────────────────────────────────────────────────────────────┐
│ persistence/db/  engine / SessionLocal (session.py)            │
│      SqlAlchemyUnitOfWork (unit_of_work.py)                    │
│      @Transactional → commit / rollback (transaction.py)       │
└───────────────────────────────────────────────────────────────┘
                         ▼
┌───────────────────────────────────────────────────────────────┐
│ models/user.py (ORM)                                                │
│   User → users ／ Session → sessions ／                        │
│   PasswordResetToken → password_reset_tokens                   │
└───────────────────────────────────────────────────────────────┘
                         ▼
                 PostgreSQL（wow schema）      
```

### 6.2 分層（Mermaid）

```mermaid
flowchart TB
  subgraph FE["前端 (Next.js)"]
    LP["登入頁"]
  end

  subgraph R["routers/auth.py"]
    RT["POST /api/login"]
  end

  subgraph SCH["schemas/auth.py"]
    S1["LoginRequest (入)"]
    S2["LoginResponse (出)"]
  end

  subgraph D["deps.py"]
    GS["get_session() → Session"]
    GA["get_auth_service()"]
  end

  subgraph SVC["services/auth_service.py       "]
    AS["AuthService.login() @Transactional"]
  end

  subgraph REPO["repositories/          "]
    UR["UserRepository"]
    SR["SessionRepository"]
  end

  subgraph DBL["persistence/db/"]
    ENG["engine / SessionLocal (session.py)"]
    UOW["SqlAlchemyUnitOfWork (unit_of_work.py)"]
    TX["@Transactional (transaction.py)"]
  end

  subgraph M["models/user.py (ORM)           "]
    UM[("users")]
    SM[("sessions")]
    RM[("password_reset_tokens")]
  end

  PG[("PostgreSQL")]

  LP -->|"HTTP /api/login"| RT
  RT -.->|"驗證輸入"| S1
  RT --> GA
  GA --> GS
  GA --> AS
  AS --> UR
  AS --> SR
  AS -.-> TX
  TX --> UOW
  UR --> ENG
  SR --> ENG
  ENG --> UM
  ENG --> SM
  ENG --> RM
  UM --> PG
  SM --> PG
  RM --> PG
  RT -.->|"回傳 + Set-Cookie"| S2
  S2 --> LP
```

### 6.3 重點

- **`schemas`** 只出現在**邊界**：router 收 `LoginRequest`、回 `LoginResponse`；
  service 內部用 domain 物件（`User`）與 repository 互動。
- **`models`（ORM）** 只在 **repository/db** 邊界出現：`User`、`Session` 在 service
  內被使用，但不外洩到 HTTP 層。
- **`deps.py`** 是唯一把「Session → repository → service → UoW」串起來的地方；
  service 不 import SQLAlchemy（只依賴 `UnitOfWork` Protocol）。
- **交易邊界在 service**（`@Transactional` → `uow.commit()`／`rollback()`），
  不是 router 也不是 repository。

> 這種圖在軟體工程裡稱為**分層架構圖（Layered Architecture Diagram）**；若強調
> 「一個請求依序流經各層」，更精確是**循序圖（UML Sequence Diagram）**（亦稱
> request flow / call flow diagram）。

## 7. 與 FastAPI 的對應

端點（實作於 `backend/routers/auth.py`）：

| 方法 | 路徑 | 說明 |
|---|---|---|
| POST | `/api/register/send-code` | 寄註冊驗證碼，並發流程 cookie |
| POST | `/api/register/verify-code` | 核對驗證碼 |
| POST | `/api/register` | 建立帳號 |
| POST | `/api/login` | 登入（設 session cookie） |
| POST | `/api/logout` | 登出（撤銷 session） |
| GET  | `/api/me` | 目前登入者 |
| POST | `/api/forgot-password` | 寄送重設連結 |
| POST | `/api/reset-password` | 以 token 重設密碼 |

實作要點：

- `get_current_user` 以 `Depends` 實作：從 `wow_session` cookie 取 token、雜湊後查 `sessions`。
- 所有 `POST` 端點掛 `require_trusted_origin`（來源白名單），`GET /api/me` 不掛。
- 回應是 dict（`{"success", "message", "user"}`），沒有另立 `LoginResponse` schema。

## 8. 遷移與資料庫決策

- **DB：PostgreSQL `wow` schema**，四張會員表由 Alembic 管理：
  `20261018_01_create_wow_schema`（房源）→ `20261019_01_create_auth_tables`（會員）。
- 版本表在 `wow.alembic_version`（`alembic/env.py` 的 `version_table_schema`）。
- 主鍵用 `sa.Uuid()`，由 Python 端 `uuid4()` 產生（DB 端不需要 `gen_random_uuid()`）；
  時間欄位一律 `DateTime(timezone=True)`。
- 原本「`wow_site` 還是 SQLite」的相容顧慮已不存在，也不需要為 SQLite 改寫型別。

## 9. 已定案與尚未實作

已定案：

1. cookie 名稱 `wow_session`；`Secure` 由 `AUTH_COOKIE_SECURE` 控制（開發 HTTP 為 `false`）。
2. 註冊需先通過 Email 驗證碼；後端註冊成功不發 session（前端註冊完成後會自動登入）。
3. 本版不做第三方登入。

尚未實作：

1. 登入裝置列表與「撤銷單一裝置」UI（`sessions` 已記錄 `user_agent`，但沒有列表端點）。
2. 滑動延長（目前固定 TTL：12 小時／記住我 30 天）。
3. 來源 IP 限流（目前只有驗證碼重寄間隔與登入失敗鎖定）。
