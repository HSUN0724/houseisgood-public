# WOW 挖屋 API（wow_site/backend）

本文件描述 `wow_site/backend`（FastAPI）對外的 HTTP API。

- **Base URL**：`http://127.0.0.1:8000`
- **路徑前綴**：`/api`
- **內容型別**：`application/json`
- **互動式文件**：`GET /docs`（Swagger UI）、`GET /openapi.json`
- **錯誤格式**：FastAPI 標準 `{"detail": "<訊息>"}`

資料來源（實作）：

| 檔案 | 內容 |
|---|---|
| `wow_site/backend/routers/meta.py` | 搜尋頁固定選項 |
| `wow_site/backend/routers/detection.py` | 偵測模型清單 / 圖片偵測 |
| `wow_site/backend/routers/auth.py` | 會員註冊 / 登入 / 密碼重設 |
| `wow_site/backend/schemas/detection.py` | 偵測請求 / 回應契約 |
| `wow_site/backend/schemas/auth.py` | 會員請求契約 |
| `wow_site/backend/recommendation/` | 需求比對、文字依據、評分（不依賴 DB） |

> 偵測相關端點需要安裝 detection extra（`uv sync --extra detection`）。未安裝時
> `GET /api/detection/models` 會回 `available: false`，`POST /api/detection/analyze` 回 503。

---

## 圖片網址

房源圖片的二進位檔存於物件儲存（SeaweedFS）；完整設計見
[`../design/storage.md`](../design/storage.md)。

| 情況 | 回傳的網址 |
|---|---|
| 591 房源（搜尋／詳情） | 由來源 id 與圖片位置推導：`<S3_PUBLIC_URL>/<bucket>/591/<source_listing_id>/<source_listing_id>_<NNN>.jpg`，例 `http://localhost:8333/rental-images/591/10109236/10109236_001.jpg` |
| 房東房源且 `house_image.storage_key` 有值 | `<S3_PUBLIC_URL>/<bucket>/<key>` |
| `storage_key` 為空 | 退回原始圖片網址 |

- 網址由後端以 `S3_PUBLIC_URL`（未設定時沿用 `S3_ENDPOINT`）組出，只是字串拼接。
- **瀏覽器直接向物件儲存取圖**，後端不代理圖片；因此這個網址必須能從瀏覽器連線
  （本機開發的預設是 `http://localhost:8333`）。
- 縮圖物件尚未產生（見 storage.md §7），因此 `thumbnail_url` 與 `url` 指向同一個
  物件，且尺寸為**原圖**。
- 圖片偵測（`POST /api/detection/analyze`）目前仍從 591 下載，尚未改走物件儲存。

---

## 偵測

> 需安裝 detection extra（或只跑 YOLO 的 `detection-yolo`）。模型權重需存在於
> `DETECTION_MODEL_DIR`（預設 `data/models/`）。`DETECTION_DEFAULT_MODEL` 可填
> **模型 ID**（`yolo26m`）或**權重檔名**（`yolo26m_best.pt`），兩者等價。

### `GET /api/detection/models`

可用偵測模型清單。

**回應 `200`**

```json
{
  "available": true,
  "reason": null,
  "models": [
    { "id": "yolo26m", "label": "YOLO26 Medium（objv1 18 類）", "weights": "yolo26m_best.pt", "available": true },
    { "id": "yoloworld-s", "label": "YOLO-World small（開放詞彙：窗戶, 桌子）", "weights": "yolov8s-worldv2.pt", "available": true },
    { "id": "siglip2-base", "label": "SigLIP 2 Base（全圖：是否含窗）", "weights": "siglip2-base-patch16-224", "available": true },
    { "id": "laya-vision", "label": "Laya Vision（全圖：是否含窗）", "weights": "laya-vision", "available": true }
  ]
}
```

| 欄位 | 型別 | 說明 |
|---|---|---|
| `available` | bool | 是否至少有一個模型可用 |
| `reason` | str \| null | 不可用原因（例如「未安裝偵測相依：…」） |
| `models[].id` | str | 模型識別碼（用於 `analyze`） |
| `models[].label` | str | 顯示名稱 |
| `models[].weights` | str | 權重檔名或 HF 目錄名 |
| `models[].available` | bool | 後端相依與權重都存在 |

**內建模型 id**：`yolo26m`、`yoloworld-s`、`yoloworld-x`、`siglip2-base`、
`laya-vision`。`yolo26m` 是 objv1 資料集訓練的 18 類模型（`yolo26m_best.pt`），
中文對照見 `backend/detection/labels/house_zh.py`。

> `id`（`yolo26m`）或 `weights`（`yolo26m_best.pt`）都可當成 `model_id` 傳入
> `POST /api/detection/analyze`。

> `siglip2-base` / `laya-vision` 只做「整張圖是否含窗」的分類，回傳的框為全圖
> （`[0, 0, W, H]`），非物件定位。

---

### `POST /api/detection/analyze`

對某房源的第 `sort_order` 張圖片跑推論。

**請求 body**

| 欄位 | 型別 | 必填 | 預設 | 說明 |
|---|---|---|---|---|
| `house_id` | int | 是 | — | 房源識別碼（`wow.house.id`） |
| `sort_order` | int | 是 | — | 圖片序號（`>= 0`） |
| `model_id` | str \| null | 否 | 後端預設模型 | 見 `GET /api/detection/models` |
| `conf` | float | 否 | `0.25` | 信心門檻，`0.05`–`0.95` |

```json
{ "house_id": 1024, "sort_order": 0, "model_id": "yoloworld-s", "conf": 0.25 }
```

**回應 `200`**

```json
{
  "model_id": "yoloworld-s",
  "image_width": 1000,
  "image_height": 563,
  "image_url": "https://img1.591.com.tw/house/....jpg",
  "detections": [
    { "label": "窗戶", "label_en": "window", "class_id": 0,
      "confidence": 0.91, "box": [120.5, 80.0, 360.2, 300.9] }
  ],
  "inference_ms": 214.3
}
```

| 欄位 | 型別 | 說明 |
|---|---|---|
| `model_id` | str | 實際使用的模型 |
| `image_width` / `image_height` | int | 原圖尺寸（像素） |
| `image_url` | str | 實際分析的圖片 URL |
| `detections[].label` | str | 顯示標籤（中文） |
| `detections[].label_en` | str | 英文識別 key |
| `detections[].class_id` | int | 類別 id |
| `detections[].confidence` | float | 信心（0–1） |
| `detections[].box` | float[4] | 原圖像素座標 `[x1, y1, x2, y2]` |
| `inference_ms` | float | 推論耗時（毫秒） |

**錯誤**

| 狀態 | 情境 |
|---|---|
| `404` | 房源或圖片不存在（`房源或圖片不存在`） |
| `502` | 圖片下載失敗（`ImageDownloadError`） |
| `503` | 偵測不可用：未安裝相依、模型載入失敗、權重不存在、功能停用 |
| `422` | 請求欄位不合法（例如 `conf` 超出範圍） |

### 批次偵測與設備標籤

`POST /api/detection/analyze` 只做單張即時推論、不寫入資料庫。全庫 11 萬張照片
的批次偵測由 `scripts/detect_house_images.py` 執行，結果寫入：

* `wow.image_detection`：每張圖的框與狀態（續跑檢查點）
* `wow.house_facility`（`source = 'vision'`）：聚合後的中文標籤，供 `facilities`
  欄位顯示

`facilities` 仍是 `string[]`，契約不變；陣列順序為 `listing` 在前、`vision` 在後，
同一標籤只出現一次。詳見 [偵測設計](../design/detection.md)。

```bash
curl -X POST "http://127.0.0.1:8000/api/detection/analyze" \
  -H "Content-Type: application/json" \
  -d '{"house_id":1024,"sort_order":0,"model_id":"yoloworld-s","conf":0.25}'
```

---

## 會員驗證

實作位於 `backend/routers/auth.py`。**路徑沒有 `/auth` 這一段**（實際是 `/api/login`、
`/api/register`…），與舊版 `docs/design/login.md` 的草案不同。

所有 `POST` 端點都經過**來源檢查**（`require_trusted_origin`）：`Origin`（缺少時退回
`Referer`）的 scheme／host／port 必須完全等於 `AUTH_ALLOWED_ORIGINS` 其中一項，否則回
`403`。比對不使用 `startswith`，避免 `https://example.com.evil.tld` 過關。

### 註冊流程（三支端點）

註冊分成「寄碼 → 核碼 → 建立帳號」三步：

1. `POST /api/register/send-code` 寄出六位數驗證碼，同時以 `Set-Cookie` 發出**流程憑證**
   `wow_register_flow`（HttpOnly、SameSite=Lax、`Path=/api/register`）。
2. `POST /api/register/verify-code` 帶同一組 email 與驗證碼，核對成功後該筆驗證紀錄才可被
   消耗。
3. `POST /api/register` 建立帳號；驗證碼與流程憑證都不會出現在 JSON 回應中。

> **註冊成功後不會自動登入**：回應不帶 `wow_session`，需要再呼叫 `/api/login`。
> 前端目前會在註冊成功後自動用同一組帳密補一次登入。

| 端點 | 請求 | 成功回應 | 失敗 |
|---|---|---|---|
| `POST /api/register/send-code` | `{"email": "a@b.com"}` | `200 {"success": true, "message": "已發送驗證碼"}` ＋ `Set-Cookie: wow_register_flow` | `409` 已註冊、`429` 重寄太快（附 `Retry-After`）、`503` 寄信失敗 |
| `POST /api/register/verify-code` | `{"email": "a@b.com", "code": "012345"}` | `200 {"success": true, "message": "驗證成功"}` | `400` 驗證碼錯誤／過期／嘗試次數過多 |
| `POST /api/register` | `{"nickname", "email", "password", "confirm_password", "agree_terms"}` | `200 {"success": true, "message": "註冊成功"}`，並清除流程 cookie | `400` 流程憑證無效或未完成驗證、`409` 已註冊 |

驗證碼為**六位數字**（保留前導零），有效期 `AUTH_CODE_TTL_SECONDS`（預設 300 秒），
重寄間隔 `AUTH_CODE_RESEND_SECONDS`（60 秒），單次流程最多 `AUTH_CODE_MAX_ATTEMPTS`（5 次）錯誤。

### 登入與登出

| 端點 | 請求 | 成功回應 |
|---|---|---|
| `POST /api/login` | `{"email", "password", "remember_me"}` | `200 {"success": true, "message": "登入成功", "user": {"id", "nickname", "email"}}` ＋ `Set-Cookie: wow_session` |
| `GET /api/me` | —（帶 cookie） | `200 {"success": true, "user": {...}}` |
| `POST /api/logout` | —（帶 cookie） | `200 {"success": true, "message": "登出成功"}`，撤銷 session 並清 cookie |

登入 cookie：`HttpOnly`、`SameSite=Lax`、`Path=/`、`Secure` 由 `AUTH_COOKIE_SECURE` 控制
（本機 HTTP 為 `false`，正式環境必須 `true`）。效期一般為 12 小時，`remember_me: true`
延長為 30 天（`AUTH_SESSION_TTL_SECONDS`／`AUTH_REMEMBER_TTL_SECONDS`）。

失敗：帳密錯誤 `401`（訊息一律「電子郵件或密碼不正確」，不透露是哪一項錯）；連續失敗
`AUTH_LOGIN_MAX_ATTEMPTS`（5 次）後帳號鎖定 `AUTH_LOGIN_LOCK_SECONDS`（900 秒），期間回 `403`。

### 忘記 / 重設密碼

| 端點 | 請求 | 成功回應 |
|---|---|---|
| `POST /api/forgot-password` | `{"email"}` | `200 {"success": true, "message": "若此電子郵件存在，我們已寄出重設連結"}` |
| `POST /api/reset-password` | `{"token", "new_password", "confirm_password"}` | `200 {"success": true, "message": "密碼更新成功"}` |

- `forgot-password` **不論帳號是否存在、甚至寄信失敗**都回相同訊息，避免帳號列舉。
- 重設連結的 token 有效期 `AUTH_RESET_TTL_SECONDS`（30 分鐘）、用過即失效；連結指向
  `AUTH_RESET_PAGE_URL`（預設 `https://wow.idv.tw:8443/reset-password`）。部署環境若有設定此變數，
  也需更新並重新啟動後端。前端自動從網址取得 token，不顯示 token 輸入欄位；缺少 token 時引導重新申請。
- `reset-password` 成功後會撤銷該會員**所有** session，並清除當前瀏覽器的 `wow_session`。

### 密碼與憑證儲存

- 密碼以 **argon2** 雜湊，`users.password_hash` 只存雜湊值。
- 驗證碼、流程憑證、重設 token、session token **都只存 HMAC／SHA-256 雜湊**；HMAC 密鑰為
  `AUTH_CODE_SECRET`（必填，未設定時寄碼會失敗）。
- 會員相關表格見 [`../db/wow-site-db.md`](../db/wow-site-db.md)，設計理由見
  [`../design/auth.md`](../design/auth.md)。

> 前端目前**尚未串接**這些端點：`/login`、`/register`、`/forgot-password`、
> `/reset-password` 仍是展示流程（狀態存在 `sessionStorage`），見
> [`../design/login.md`](../design/login.md)。

---

## 管理後台

實作位於 `backend/routers/admin_auth.py`，設計說明見
[`../design/admin.md`](../design/admin.md)。管理員帳號與會員完全分開
（`wow.admin_users`）；沒有註冊頁，帳號由
`uv run python -m scripts.admin_cli create` 建立。

所有 `POST` 端點都經過 `require_trusted_origin`（規則同會員 API），登入另有
IP 限流（5 分鐘 10 次）。

| 端點 | 請求 | 成功回應 | 失敗 |
|---|---|---|---|
| `POST /api/admin/auth/login` | `{"email", "password"}` | `200 {"success": true, "message": "登入成功", "admin": {...}}` ＋ `Set-Cookie: wow_admin_session` | `401` 帳密錯誤／停用／鎖定（同一則訊息）、`403` 來源不被允許、`429` 太頻繁 |
| `POST /api/admin/auth/logout` | —（帶 cookie） | `200 {"success": true, "message": "已登出"}` | — |
| `GET /api/admin/auth/me` | —（帶 cookie） | `200 {"admin": {...}}` | `401` 未登入或登入失效 |
| `POST /api/admin/auth/change-password` | `{"current_password", "new_password"}` | `200 {"success": true}` | `400` 目前密碼錯誤或新密碼不合格、`401`、`403` 來源不被允許 |
| `GET /api/admin/admins` | — | `200 {"admins": [...]}` | `401`、`403` 缺少 `admin:manage` |
| `POST /api/admin/admins` | `{"email", "display_name", "role"}` | `200 {"admin", "initial_password"}`（一次性密碼只回這次） | `403`、`409` Email 重複、`422` |
| `PATCH /api/admin/admins/{id}` | `{"role"?, "enabled"?}` | `200` 帳號 | `403`、`404`、`409` 最後一位 super_admin |
| `POST /api/admin/admins/{id}/reset-password` | — | `200 {"admin", "initial_password"}` | `403`、`404` |
| `POST /api/admin/admins/{id}/force-password-change` | — | `200` 帳號 | `403`、`404` |
| `GET /api/admin/audit` | `action`、`admin_id`、`created_from`、`created_to`、`include_login_success`、`page`、`per_page` | `200` 分頁結果 | `401`、`403` 缺少 `audit:view` |
| `GET /api/admin/dashboard` | —（帶 cookie） | `200`，見下方 | `401` 未登入、`403` 缺少 `dashboard:view` |
| `GET /api/admin/dashboard/trends` | `days`（1–90，預設 30） | `200` 每日趨勢 | `401`、`403`、`422` 天數超出範圍 |
| `GET /api/admin/dashboard/quality/{key}` | `page`、`per_page`（≤200） | `200` 房源清單 | `401`、`403`、`404` 不認得的 key |
| `GET /api/admin/jobs` | —（帶 cookie） | `200` 任務目錄＋排程＋最近紀錄＋worker 心跳 | `401`、`403` 缺少 `job:view` |
| `GET /api/admin/jobs/{id}` | —（帶 cookie） | `200` 單筆（含 `log_tail`） | `401`、`403`、`404` |
| `POST /api/admin/jobs/{key}/run` | `{"params": {...}}`（可省略） | `200 {"message", "job": {...}}` | `403`、`404`、`409` 已在排隊／執行中、沒有在線 worker、任務已停用、參數與表頭不符、`422` 參數值不合法 |
| `POST /api/admin/jobs/{id}/cancel` | 空 body | `200 {"message", "job": {...}}` | `403`、`404`、`409` 已結束 |
| `PATCH /api/admin/jobs/schedules/{key}` | `{"enabled", "kind", "every_minutes"? , "recurrence"?}` | `200` 任務定義（含排程） | `403`、`404`、`422` 排程組合不合法 |
| `POST /api/admin/jobs/schedule-preview` | `{"kind", "every_minutes"?, "recurrence"?, "count"?}` | `200 {"next_runs": [...], "warning": null}` | `403` |
| `GET /api/admin/jobs/batches` | — | `200 {"batches": [...], "problems": [...]}`：`scripts/` 裡帶表頭的批次 | `401`、`403` |
| `POST /api/admin/jobs/definitions` | `{"script", "params", "label", ...}`（`key` 由伺服器配發） | `200` 任務定義（含配發的 `key`） | `403` 缺少 `admin:manage`、`422` 模組沒有表頭或參數不合法 |
| `PATCH /api/admin/jobs/definitions/{key}` | `{"params"?, "label"?, "description"?, "timeout_seconds"?, "default_every_minutes"?, "enabled"?}` | `200` 任務定義 | `403`、`404`、`422` 參數不合法或逾時超過上限 |
| `PUT /api/admin/jobs/definitions/{key}/trigger` | `{"key": 3\|null, "condition"?}` | `200` 任務定義（含 `trigger`） | `403`、`404`、`422` 循環／以自己為前置／找不到來源 |
| `DELETE /api/admin/jobs/definitions/{key}` | — | `200 {"success": true, "message": "已刪除"}` | `403`、`404`、`409` 任務正在排隊／執行中 |
| `POST /api/admin/jobs/definitions/{key}/notifications` | `{"email"}` | `200` 任務定義（含 `notifications`） | `403`、`404`、`409` 重複、`422` Email 格式 |
| `PATCH /api/admin/jobs/definitions/{key}/notifications` | `{"alert_cooldown_minutes"}`（`null` = 跟隨全域） | `200` 任務定義 | `403`、`404`、`422` 超出 0–1440 |
| `POST /api/admin/jobs/definitions/{key}/notifications/test` | `{"email"}` | `200 {"message": "測試信已寄出"}` | `403`、`404` 信箱不在清單、`422` SMTP 未設定或寄送失敗 |
| `PATCH /api/admin/jobs/definitions/{key}/notifications/{email}` | `{"enabled"}` | `200` 任務定義 | `403`、`404` |
| `DELETE /api/admin/jobs/definitions/{key}/notifications/{email}` | — | `200` 任務定義 | `403`、`404` |

`admin` 物件：

```json
{
  "id": 1,
  "email": "ops@wow.idv.tw",
  "display_name": "營運",
  "role": "operator",
  "permissions": ["dashboard:view", "job:run", "job:view"],
  "must_change_password": false,
  "password_expired": false
}
```

`must_change_password` 或 `password_expired` 為 true 時，除了 `/api/admin/auth/me`
與 `/api/admin/auth/change-password` 以外，所有 `/api/admin/*` 都會回
`403 {"detail": "需要先修改密碼才能使用其他功能"}`。

- 管理員 cookie：`HttpOnly`、`SameSite=Strict`、`Path=/`、`Secure` 由
  `AUTH_COOKIE_SECURE` 控制；效期固定 8 小時（`ADMIN_SESSION_TTL_SECONDS`），
  閒置 60 分鐘（`ADMIN_SESSION_IDLE_SECONDS`）失效，不提供「記住我」。
- 連續失敗 `ADMIN_LOGIN_MAX_ATTEMPTS`（5 次）後鎖定 15 分鐘；鎖定期間即使密碼
  正確也回 `401`，訊息與帳密錯誤相同。
- 角色：`super_admin`／`operator`／`reviewer`；權限對照見
  [`../design/admin.md`](../design/admin.md)。之後的 `/api/admin/*` 端點以
  `require_permission(...)` 檢查——未登入回 `401`，權限不足回 `403`。
- `permissions` 只用來決定前端要顯示哪些入口；真正的檢查在 API。

### `GET /api/admin/dashboard`

系統儀表板，一次回傳整頁需要的統計（即時查詢，不做快取）。
設計說明見 [`../design/admin.md`](../design/admin.md) §8。

```json
{
  "generated_at": "2026-11-01T10:40:00Z",
  "listings": {"total": 24686, "active": 11847, "new_today": 0, "delisted_today": 0, "new_7d": 14247},
  "freshness": [
    {
      "key": "crawl_scan",
      "label": "591 列表掃描",
      "last_at": "2026-10-30T18:16:25Z",
      "age_hours": 40.4,
      "warn_hours": 24,
      "stale_hours": 36,
      "status": "stale"
    }
  ],
  "quality": [{"key": "no_renovation", "label": "無裝潢推估", "count": 1057}],
  "members": {"users": 10, "users_today": 1, "active_7d": 10, "sessions": 12, "favorites": 11, "conversations": 27},
  "landlord": {"by_status": {"unpublished": 1, "published": 0, "withdrawn": 0}},
  "system": {
    "db_size_bytes": 291485375,
    "alembic_current": "20261102_01",
    "alembic_head": "20261102_01",
    "alembic_in_sync": true,
    "app_version": "1.1.0",
    "environment": "production"
  }
}
```

- `freshness[].status`：`ok`／`warn`／`stale`，由後端依 `settings` 的門檻
  判斷；`last_at` 為 `null` 代表從未執行，狀態一律 `stale`。
- `quality` 的數字以 `listings.active` 為分母。`landlord.by_status` 一定會
  出現三個狀態，沒有資料時為 `0`。
- `system.alembic_in_sync = false` 代表資料庫版本與程式碼的 migration 不一致。

### `GET /api/admin/dashboard/trends`

近 N 天的每日計數，**以台北時間分日**，沒有資料的日期補 0：

```json
{
  "generated_at": "2026-11-01T10:40:00Z",
  "days": 30,
  "new_listings": [{"date": "2026-11-01", "count": 0}],
  "delisted":     [{"date": "2026-11-01", "count": 0}],
  "new_users":    [{"date": "2026-11-01", "count": 1}],
  "logins":       [{"date": "2026-11-01", "count": 14}]
}
```

- `days` 限制 1–90，預設 30
- `delisted` 是「同步判定下架」的時間，不是房東撤掉的時間
- 每個序列的天數一定等於 `days`（service 補 0）

### `GET /api/admin/dashboard/quality/{key}`

品質表的 drill-down，只列**上架中**的房源：

```json
{
  "key": "no_coord",
  "label": "無座標",
  "total": 32,
  "page": 1,
  "per_page": 50,
  "pages": 1,
  "items": [
    {"id": 11071, "title": "南港小套房", "rent": 10500,
     "address": "台北市南港區民權二段", "district": "南港區",
     "source_url": "https://www.591.com.tw/…"}
  ]
}
```

`key` 只接受 `no_renovation`／`no_inference`／`no_image`／`no_coord`／
`no_transit`，其他一律 `404`。

### 批次任務

實作位於 `backend/routers/admin_jobs.py`，設計說明見
[`../design/admin.md`](../design/admin.md) §9。

`GET /api/admin/jobs`：

```json
{
  "generated_at": "2026-11-02T10:00:00Z",
  "jobs": [
    {
      "key": 3,
      "label": "示範任務（成功）",
      "description": "每秒印一行，共 10 行後成功結束。",
      "runner": "server",
      "estimated_seconds": 10,
      "timeout_seconds": 120,
      "cancellable": true,
      "danger": false,
      "schedule": {"enabled": false, "every_minutes": 5, "next_run_at": null, "last_enqueued_at": null},
      "last_job": null
    }
  ],
  "recent": [
    {
      "id": 1,
      "key": 3,
      "label": "示範任務（成功）",
      "status": "succeeded",
      "runner": "server",
      "requested_at": "2026-11-02T09:59:50Z",
      "started_at": "2026-11-02T09:59:51Z",
      "finished_at": "2026-11-02T10:00:01Z",
      "duration_seconds": 10.0,
      "exit_code": 0,
      "message": null,
      "worker_id": "wow-server:4242",
      "cancel_requested": false,
      "known": true
    }
  ],
  "workers": [
    {
      "worker_id": "wow-server:4242",
      "runner": "server",
      "hostname": "wow-server",
      "pid": 4242,
      "started_at": "2026-11-02T09:00:00Z",
      "last_seen_at": "2026-11-02T09:59:58Z",
      "online": true,
      "seconds_since_seen": 2.0
    }
  ],
  "offline_seconds": 120
}
```

- `status`：`pending`／`running`／`succeeded`／`failed`／`cancelled`。
- `jobs[]` 另有 `script`／`action`（對應白名單）、`enabled`、
  `alert_cooldown_minutes`（`null` = 跟隨全域）與 `notifications`
  （`[{"email", "enabled"}]`，失敗通知收件人）。
- `recent[]` 的每筆有 `alert_sent_at`（通知寄出時間）與 `alert_error`
  （寄送失敗原因）；沒寄（沒有收件人、冷卻中）時都是 `null`。
- 回應根層有 `smtp_configured`（沒設 SMTP 時通知寄不出去）與
  `alert_cooldown_minutes`（同任務的通知冷卻）。
- `recent` 只回最近 20 筆；輸出尾端要另外打 `GET /api/admin/jobs/{id}`。
- `known = false` 代表任務已從目錄移除，歷史紀錄仍看得到。
- 手動執行只排隊，實際執行由 worker 負責；worker 不在線時 `workers` 會是空
  陣列或全部 `online: false`，此時 `POST .../run` 直接回 `409`。

### 任務目錄

任務存在資料庫（`wow.admin_job_definition`），但只能從
`backend/jobs/scripts.py` 的白名單挑「腳本＋動作」，指令與 `runner` 由程式碼
決定：

```http
GET /api/admin/jobs/batches
200 {"batches": [{"module": "scripts.demo_job", "label": "示範任務",
                  "summary": "示範用的批次任務。", "runner": "server",
                  "timeout_seconds": 180, "estimated_seconds": 10,
                  "default_every_minutes": 60, "danger": false,
                  "params": [{"name": "mode", "label": "模式", "type": "choice",
                              "default": "sleep", "required": false,
                              "min": null, "max": null,
                              "choices": ["sleep", "fail", "long"], "help": ""}]}],
     "problems": []}

POST /api/admin/jobs/definitions
{"script": "scripts.demo_job", "params": {"mode": "fail"},
 "label": "重試失敗", "timeout_seconds": 120, "default_every_minutes": 15}
→ 200（`key` 由序列配發；runner 與逾時上限由表頭決定）

PUT /api/admin/jobs/definitions/7/trigger
{"key": 3, "condition": "success"}
→ 200（condition 可為 success／failure／always；每個任務最多一個前置，
   傳 {"key": null} 可清除）

PATCH /api/admin/jobs/definitions/{key}
{"enabled": false}     → 停用（不刪除，歷史紀錄仍看得到）
```

`key` 建立後不可改；只有 `admin:manage`（超級管理員）能新增或調整。

`DELETE` 會**一併刪除排程**，但保留歷史執行紀錄（`recent` 裡出現
`known: false`，名稱退回 key）。有 `pending`／`running` 的執行時回 `409`。

### 排程

`schedule` 物件有兩種型態（`kind`），時間一律以**台北時間**解讀：

```json
// 每隔 15 分鐘
{"enabled": true, "kind": "interval", "every_minutes": 15,
 "recurrence": null, "next_run_at": "…", "last_enqueued_at": "…"}

// 每年 11 月 1 日 03:00（空陣列 = 不限制）
{"enabled": true, "kind": "calendar", "every_minutes": null,
 "recurrence": {"months": [11], "days": [1], "hours": [3], "minutes": [0]},
 "next_run_at": "…", "last_enqueued_at": "…"}
```

`hours`／`minutes` 不可為空；`日=31` 會跳過小月；永遠不會發生的組合
（例如 2 月 30 日）回 `422`。舊的 `{"enabled": true, "every_minutes": 5}`
仍然可用（`kind` 預設 `interval`）。

預覽：

```http
POST /api/admin/jobs/schedule-preview
{"kind": "calendar", "recurrence": {"months": [11], "days": [1], "hours": [3], "minutes": [0]}}

200 {"next_runs": ["2027-10-31T19:00:00Z", "…"], "warning": null}
```

`next_runs` 是 UTC（前端換成本地時間顯示）；參數不合法或永遠不會執行時
`next_runs` 為空、`warning` 帶說明。

### 搜尋頁輪播

| 方法 | 路徑 | 權限 | 說明 |
|---|---|---|---|
| GET | `/api/promos` | 公開 | 刊登中的輪播圖 `{slides: [{id, title, image_url, description, link_url}]}`，`image_url` 為 null 時是文字卡片；`Cache-Control: max-age=60` |
| GET | `/api/admin/promos` | `promo:manage` | 全部輪播圖（含停用、過期），多了 `sort_order`、`enabled`、`starts_at`、`ends_at` |
| POST | `/api/admin/promos` | `promo:manage` | multipart：`payload`（JSON：`title?`、`description?`、`link_url?`、`enabled?`、`starts_at?`、`ends_at?`）＋ `image?`；排在最後。不附 `image` 時 `link_url` 須為外部網址，後端抓它的分享預覽（最多約 10 秒） |
| PATCH | `/api/admin/promos/{id}` | `promo:manage` | 只送要改的欄位；`link_url`／`starts_at`／`ends_at` 送 null 代表清除 |
| POST | `/api/admin/promos/{id}/move` | `promo:manage` | `{"direction": "up" \| "down"}`，回傳新的完整順序 |
| DELETE | `/api/admin/promos/{id}` | `promo:manage` | 刪除資料列與圖片檔，回 204 |

錯誤：找不到 404；圖片格式、連結或期間不合法 422。

---

## 附註

- `house_id` 為**整數**（對應資料庫 `wow.house.id`，bigint）；改用 PostgreSQL 後
  不再使用來源站台的字串 ID（結構見 [`../db/wow-site-db.md`](../db/wow-site-db.md)）。
- 後端不開放任意圖片 URL 進 `analyze`（避免 SSRF）；圖片一律以
  `house_id` + `sort_order` 由後端反查。
- 開發時前端（`wow_site/frontend`）以 `next.config.ts` 的 `rewrites` 將 `/api/*`
  代理到本服務，瀏覽器端為同源請求、免 CORS。

---

## 搜尋與比較（v1.1.0 起）

前端改由 wow-take5 的介面取代，搜尋相關端點沿用它的契約。資料來自
`lateterm`／`app`（見 [`../db/wow-site-db.md`](../db/wow-site-db.md) §13）。

### `GET /api/meta`

搜尋頁的固定選項。回應：

```json
{
  "districts": ["大安區", "..."],
  "rental_types": {"1": "整層住家", "2": "獨立套房", "3": "分租套房", "4": "雅房"},
  "furniture": {"bathtub": "浴缸", "...": "..."},
  "amenities": {"has_tv": "電視", "...": "..."},
  "basic_item_keys": ["has_tv", "has_sofa", "..."]
}
```

### `POST /api/search`

```json
{
  "rent_min": 8000,
  "rent_max": 20000,
  "rental_types": [2],
  "districts": ["大安區"],
  "bedrooms": 1,
  "living_rooms": null,
  "bathrooms": null,
  "area_min": 8,
  "area_max": 20,
  "furniture": [{"label": "bathtub", "role": "required"}],
  "amenities": [{"label": "has_tv", "role": "preferred"}],
  "keywords": ["隔音"],
  "page": 1,
  "page_size": 18
}
```

`page_size` 預設 18、上限 50。18 可被 1、2、3 整除，對應結果卡片的
手機 1 欄／平板 2 欄／桌機 3 欄，避免每頁最後一排右邊留下空格。零結果時
`relaxations` 會回可放寬的條件（租金、行政區、房廳衛、家具、關鍵字），
供前端一鍵重搜。

`/api/search`、`/api/search/rank`、`/api/search/rent-median` 與
`/api/search/map` 都接受選用的 `bounds`，用來限制在地圖可視範圍內：

```json
{"bounds": {"north": 25.06, "south": 25.02, "east": 121.58, "west": 121.52}}
```

`north > south`、`east > west`（台北不跨 180 度經線），緯度 -90..90、
經度 -180..180。其他篩選條件與排名規則不變。

### `POST /api/search/map`

地圖標記專用，回輕量資料（不含完整房源內容），條件與 `/api/search` 共用同一套
filter builder：

```json
{
  "bounds": {"north": 25.06, "south": 25.02, "east": 121.58, "west": 121.52},
  "rental_types": [2]
}
```

```json
{
  "markers": [
    {
      "id": 6699,
      "latitude": 25.0485295,
      "longitude": 121.5244036,
      "rent": 23800,
      "district": "中山區",
      "area_ping": 9.0,
      "rental_type": "獨立套房",
      "image_url": "https://…/591/21922040/21922040_001.jpg",
      "amenities": ["冰箱", "冷氣", "電視", "床"],
      "approximate": true
    }
  ],
  "truncated": false
}
```

- 沒有經緯度的房源不會出現在標記裡。
- `approximate: true` 代表座標只到巷弄／路段等級或未驗證，前端需標示為推估位置。
- 上限 3,000 筆；超過時 `truncated: true`，前端提示使用者放大地圖。

### `POST /api/search/rank`

```json
{
  "criteria": { "...": "同 /api/search" },
  "preferences": {"version": 1, "priorities": [{"key": "mrt_500", "threshold": 500}]}
}
```

`priorities` 最多 8 項，權重依序遞減（1.0 / 0.6 / 0.4…）；基本條件 40 分、優先
條件 60 分。回應每張卡片多了 `rank`（分數、逐項依據、`reliable`）。

### `GET /api/listings/{id}`

房源明細：照片（SeaweedFS 網址）、家具偵測證據、捷運／公車距離、同類百分位
雷達圖，以及 `deposit`、`management_fee` 等費用欄位。已下架的刊登仍可開啟
（`delisted: true`）。

`latitude`／`longitude` 可能為 `null`（沒有座標）；`approximate: true` 代表座標只到
巷弄／路段等級或未驗證，前端應標示為推估位置，不可視為精確門牌。

### `POST /api/compare`、`POST /api/compare/personal`（需登入）

1–4 間房屋的並排比較；`personal` 版本額外回個人化分數、硬性條件檢查與
「需要確認」提示。

### 收藏（需登入）

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/favorites` | 最近加入的在前；已下架的收藏仍會列出 |
| PUT | `/api/favorites/{listing_id}` | 只能收藏仍在架上、租金在範圍內的刊登 |
| DELETE | `/api/favorites/{listing_id}` | 移除 |

### AI 助手（需登入）

| 方法 | 路徑 | 說明 |
|---|---|---|
| POST | `/api/assistant/chat` | SSE；事件為 `status` / `result` / `error` |
| POST | `/api/assistant/relax` | 套用某一條放寬建議 |
| POST | `/api/assistant/more` | 同一組條件換頁 |
| GET | `/api/conversations` | 對話列表 |
| GET | `/api/conversations/{id}` | 單一對話與訊息 |
| DELETE | `/api/conversations/{id}` | 刪除對話 |

- 需要 `GEMINI_API_KEY`；未設定時回 503，其他功能不受影響。
- 每位會員每小時 20 次（`ASSISTANT_RATE_LIMIT` / `ASSISTANT_RATE_WINDOW_SECONDS`），
  超過回 429 並附 `Retry-After`。
- 串流經過前端的 `/api` rewrite 不會被緩衝（已實測）。

### 回應型別

v1.1.0 起所有端點都有 `response_model`（`backend/schemas/listing.py`、
`backend/schemas/assistant.py`），`/openapi.json` 可取得完整欄位定義。
`tests/test_api_contract.py` 會比對實際回應與模型的欄位集合——service 新增欄位
而模型沒跟上時，測試會失敗（避免 FastAPI 靜默過濾掉欄位）。
