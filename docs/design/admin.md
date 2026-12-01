# 管理後台：登入、角色與權限

管理後台（`/admin`）供工作人員使用：查看系統狀況、執行批次、審核房東資料。
本文件記錄 Phase 1（登入與權限骨架）的設計；後續功能的規格補在各節。

| 檔案 | 內容 |
|---|---|
| `backend/models/admin.py` | `admin_users`、`admin_sessions`、`admin_audit_log` |
| `backend/security/admin_permissions.py` | 角色、權限與對照表（唯一的權限來源） |
| `backend/services/admin_auth_service.py` | 登入、登出、每次請求的身分確認 |
| `backend/services/admin_account_service.py` | 建立帳號、改角色、停用、重設密碼 |
| `backend/routers/admin_auth.py` | `/api/admin/auth/*`、`require_admin`、`require_permission` |
| `scripts/admin_cli.py` | 管理員帳號的維護工具 |
| `frontend/proxy.ts` | 未登入時把 `/admin/*` 導向登入頁 |
| `frontend/components/admin/*` | 後台外框、登入守門、權限守門 |

---

## 1. 為什麼與會員帳號分開

管理員用獨立的 `wow.admin_users`／`wow.admin_sessions`，**不是** `wow.users`
加上一個 `role` 欄位：

- 租客帳號不可能因為資料誤改或未來功能而取得後台權限。
- 兩種登入的效期、鎖定、稽核規則不同（管理員 8 小時、無「記住我」）。
- 會員的登入紀錄與統計不受後台操作影響。
- cookie 名稱不同（`wow_session` vs `wow_admin_session`），會員憑證不可能被
  當成管理員憑證。

`require_admin` 只讀 `wow_admin_session`；測試 `test_me_ignores_member_session_cookie`
固定這件事。

---

## 2. 角色與權限

程式**只檢查權限**，不直接比對角色名稱。要調整「哪個角色能做什麼」時，
只改 `ROLE_PERMISSIONS`。

| 功能 | 權限 | super_admin | operator | reviewer |
|---|---|:--:|:--:|:--:|
| 儀表板 | `dashboard:view` | ✓ | ✓ | ✓ |
| 批次任務檢視 | `job:view` | ✓ | ✓ | ✓ |
| 批次任務建立／取消 | `job:run` | ✓ | ✓ | |
| 房東資料檢視 | `landlord:view` | ✓ | | ✓ |
| 房東審核 | `landlord:review` | ✓ | | ✓ |
| 房東聯絡資訊 | `landlord:pii` | ✓ | | ✓ |
| 搜尋頁輪播 | `promo:manage` | ✓ | ✓ | |
| 管理員管理 | `admin:manage` | ✓ | | |
| 稽核紀錄 | `audit:view` | ✓ | | |

角色名稱（畫面用）：超級管理員、營運人員、審核人員。

### 新增權限

1. 在 `Perm` 加值；
2. 更新 `ROLE_PERMISSIONS`；
3. 更新 `tests/test_admin_permissions.py`（對照表每一格都有測試，漏改會紅）。

### 新增角色

還要改 `wow.admin_users.role` 的 CHECK constraint，需另寫一支 migration。

---

## 3. 登入流程

```
POST /api/admin/auth/login
  → require_trusted_origin（CSRF：Origin／Referer 必須在 auth_allowed_origins）
  → IP 限流（5 分鐘 10 次）
  → 查帳號（FOR UPDATE）
  → 鎖定中／停用／密碼錯誤 → 401，同一則訊息
  → 成功：重設失敗次數、寫 admin_sessions、寫稽核
  → Set-Cookie: wow_admin_session
```

| 項目 | 設定 | 設定檔欄位 |
|---|---|---|
| Cookie 名稱 | `wow_admin_session` | `admin_cookie_name` |
| 屬性 | `HttpOnly`、`SameSite=Strict`、`Secure`（正式）、`Path=/` | `auth_cookie_secure` |
| 絕對效期 | 8 小時 | `admin_session_ttl_seconds` |
| 閒置逾時 | 60 分鐘 | `admin_session_idle_seconds` |
| `last_seen_at` 更新節流 | 5 分鐘 | `admin_session_touch_seconds` |
| 失敗鎖定 | 5 次 / 15 分鐘 | `admin_login_max_attempts`、`admin_login_lock_seconds` |
| 登入限流 | 10 次 / 5 分鐘 / IP | `admin_login_rate_limit` |
| 密碼長度 | 12 碼 | `admin_min_password_length` |

`Path=/` 是刻意的：Next 的 proxy 要看到 cookie 才能做頁面導向。管理員 cookie
會一併送到會員 API，但那些 API 不讀它，沒有影響。

### 401 與 403 的分工

- **401**：沒有 cookie、session 過期／撤銷／閒置過久、帳號停用。
- **403**：已登入，但角色沒有該權限。

已登入的人知道某個功能存在是可以接受的，分開回應也比較好除錯。

---

## 4. 每次請求的身分確認

`require_admin` 依序檢查：

1. cookie 有值；
2. `token_hash` 對得上、未撤銷、未過期；
3. 帳號存在且 `status = 'A'`；
4. 角色字串認得（資料庫有未知值時視同未登入）；
5. 閒置時間未超過上限（超過就撤銷）。

通過後回傳 `AdminPrincipal`（含換算好的權限集合）。
`require_permission(*perms)` 再檢查權限。

---

## 5. 稽核

`wow.admin_audit_log` 目前記錄：

| action | 時機 |
|---|---|
| `admin.login.success` / `admin.login.failure` | 每次登入；失敗含 `reason`（`unknown_email`／`bad_password`／`disabled`／`locked`／`unknown_role`）與嘗試的 Email |
| `admin.logout` | 登出 |
| `admin.account.create` / `.role_change` / `.disable` / `.enable` / `.password_reset` | CLI 與之後的管理頁 |

規則：

- 不寫密碼、token、cookie。
- `detail` 只放判斷問題所需的欄位（如角色變更的 before／after）。
- `admin_id` 在帳號刪除後設為 NULL，紀錄本身保留。

---

## 6. 帳號維護（CLI）

```bash
cd wow_site   # 需要 DATABASE_URL 指向正確的資料庫
uv run python -m scripts.admin_cli create --email ops@wow.idv.tw --name 營運 --role operator
uv run python -m scripts.admin_cli list
uv run python -m scripts.admin_cli set-role --email ops@wow.idv.tw --role reviewer
uv run python -m scripts.admin_cli reset-password --email ops@wow.idv.tw
uv run python -m scripts.admin_cli disable --email ops@wow.idv.tw
uv run python -m scripts.admin_cli enable --email ops@wow.idv.tw
```

- 密碼用 `getpass` 互動輸入兩次，不接受參數或環境變數。
- 改角色、重設密碼、停用都會**撤銷該帳號所有 session**，新權限立即生效。
- 不可降級或停用最後一位啟用中的 `super_admin`：檢查時以 `FOR UPDATE` 鎖定
  所有 super_admin，避免兩個操作同時把最後一位降光。

---

## 7. 前端

```
app/admin/(auth)/login     登入頁（不套後台外框）
app/admin/(console)/       AdminGate → AdminShell → 頁面
proxy.ts                   只有 cookie 存在性檢查，導向用
```

- `proxy.ts` 只看 cookie **存不存在**；真正的驗證在 `AdminGate`（打
  `/api/admin/auth/me`）。cookie 過期但還在時，proxy 放行、API 回 401。
- `AdminGate` 收到 401 時會**先呼叫登出**（讓後端把 cookie 清掉）再導向
  登入頁。少了這一步，proxy 會把登入頁又 307 回 `/admin`，兩個地方互相彈，
  畫面就永遠停在「確認登入狀態…」。登入頁會顯示「登入已失效」。
- 不是 401 的失敗（例如後端連不上）**不導頁**，留在畫面上顯示錯誤與「重試」，
  否則同樣會在 proxy 之間來回彈。
- 根 layout 的 `SiteChrome` 在 `/admin` 底下不渲染租客的導覽列、頁尾與聊天
  按鈕，`/admin` 因此不會打會員的 `/api/me`。
- 側欄項目由 `lib/admin-nav.ts` 定義：`enabled`（功能是否完成）＋權限兩層
  過濾。Phase 1 只有儀表板。
- `lib/admin-path.ts` 的 `safeNext` 只接受 `/admin` 底下的相對路徑，避免
  `?next=` 造成 open redirect。

---

## 8. 系統儀表板

`GET /api/admin/dashboard`，一次回傳整頁。三種角色都有 `dashboard:view`，
內容只有計數與時間，沒有任何會員或房東的個資，因此不必依角色過濾欄位。

### 為什麼是即時查詢

在正式資料量（2.4 萬筆刊登、1.2 萬筆上架中）實測整支 API 約 0.2 秒，
拆開來看：

| 查詢 | 毫秒 |
|---|---|
| 房源統計（`lateterm.listing` × `source_listings`） | ~50 |
| 資料品質（5 個 `NOT EXISTS`） | ~45 |
| 新鮮度（6 個 `max()` 子查詢） | ~10 |
| 會員、房東、資料庫大小、alembic 版本 | ~10 |

所以**不做快照表**：快照只會換來「畫面上的數字是舊的」這種更難查的問題。
`SET LOCAL statement_timeout = 5s` 讓慢查詢直接失敗，而不是拖住連線。

### 資料來源

| 區塊 | 來源 |
|---|---|
| 房源數量 | `lateterm.listing` 與 `lateterm.source_listings`（`is_active`、`first_seen_at`、`delisted_at`） |
| 資料新鮮度 | `source_listings.last_seen_at`、`listing.crawled_time`、`app.listing_inference.inferred_at`、`app.listing_transit.computed_at`、`wow.listing_renovation.analyzed_at`、`wow.listing_photo_feature.analyzed_at` |
| 資料品質 | 上架中刊登缺座標／缺照片／無裝潢推估／無交通／無家具推論 |
| 會員 | `wow.users`、`wow.sessions`（只算未撤銷且未過期）、`wow.favorite`、`wow.conversation` |
| 房東 | `wow.landlord_listing` 依 `status` 分組（此刻沒有 ORM 模型，用 `text()` 讀） |
| 系統 | `pg_database_size()`、`wow.alembic_version`、程式版本與環境 |

### 「今天」與門檻

- 「今日新增／下架」一律以**台北時間**的 00:00 為界（伺服器可能跑在 UTC）。
- 「7 日內新增」是滾動七天，與搜尋頁的用法一致，不是日曆週。
- 新鮮度門檻放在 `settings`（小時），達到黃燈、達到紅燈：

| 群組 | 項目 | 黃燈 | 紅燈 |
|---|---|---|---|
| `sync` | 591 列表掃描、591 詳情抓取、家具推論、交通距離 | 24 | 36 |
| `model` | 裝潢等級、浴室乾濕分離 | 72 | 168（7 天） |

同步鏈的四項共用一組門檻，理由是它們**同源**：家具推論與交通距離是
`app.listing_inference`／`app.listing_transit`，由 `sync_source_data` 從來源 DB
同步，源頭就是 591 批次。591 停掉時另外兩項必然一起停，門檻若各自設定就會
出現「591 已經紅燈、家具推論還停在黃燈」的矛盾畫面。

邊界採「達到就算」（剛好 24 小時是黃燈）。**從未執行過一律紅燈**：
沒有資料比資料過期更嚴重。判斷只在
`backend/services/admin_dashboard_service.py` 一處，前端只把 `status`
轉成顏色，不重算。

### 前端

- 進頁面時抓一次；「重新整理」按鈕與**切回分頁**時再抓。**不做定時輪詢**，
  後台開著一整天不該每分鐘打一次資料庫。
- 紅燈會在上方跳橫幅（「591 列表掃描 已 40 小時未更新（門檻 36 小時）」）；
  黃燈只留在清單裡，不跳橫幅，避免噪音。
- 狀態只用右側徽章的**文字＋顏色**表達（沒有圓點）。每一列的門檻不同
  （同步鏈 24／36、模型批次 72／168），所以清單下方用小字列出分組：
  ```
  注意／過期門檻
  24／36 小時：591 列表掃描、591 詳情抓取、家具推論、交通距離
  72／168 小時：裝潢等級、浴室乾濕分離
  ```
  小字由回應裡實際的 `warn_hours`／`stale_hours` 分組產生（`thresholdGroups`），
  不是寫死的清單，調門檻時畫面會自己跟著變。不用 tooltip：滑鼠要對準、
  手機點不出來，原生 `title` 還要停留一秒。
- `FRESHNESS_TONE` 的 class 只出現在 `lib/admin-dashboard.ts`，所以
  `tailwind.config.ts` 的 `content` 必須包含 `./lib/**/*`；漏掉時那些 class
  會被 purge，畫面看起來像「沒上色」而不會報錯。
- `system.alembic_in_sync = false` 時系統區塊變紅字並說明原因——部署到一半
  或程式碼與資料庫版本不一致，是後台最該先看到的事。

### 每日趨勢（`GET /api/admin/dashboard/trends`）

- 區間可選 7／30／90 天，預設 30；**單日以台北時間切日**
- 四個序列：房源新增／下架、新會員／登入
- 直接用既有的 `*_at` 欄位 `group by date(...)`，**不做快照表**：實測 4 條查詢
  合計約 50 ms。缺的日期在 service 補 0（不要用 `generate_series` 逐日
  subquery，會慢一個數量級）。
- `lateterm` 每天被全量覆蓋，但 `first_seen_at`／`delisted_at` 是來源資料的
  一部分，會跟著同步保留，所以趨勢可以回溯。
- **下架時間是「同步判定下架」的時間**，不是房東撤掉的時間；圖下方有註明。
- 前端是手寫 SVG 折線（`components/admin/TrendChart.tsx`），沒有引入圖表套件；
  座標軸文字放在 SVG 外面，避免 `viewBox` 拉伸時文字變形。

### 資料品質清單（`GET /api/admin/dashboard/quality/{key}`）

- 儀表板品質表的數字現在是連結，點進去是 `/admin/quality/{key}`
- 只列**上架中**的房源（分母與儀表板一致），每頁 50 筆、可翻頁
- 回傳 id、標題、行政區、地址、租金、591 原始連結
- 行政區來自 `lateterm.ml_listing_features`（與 `source_listings` 1:1，實測
  24,686 對 24,686，用 outer join 才不會漏掉沒特徵的房源）
- 五種條件與儀表板共用 `_missing_condition()`，兩邊不會算不一樣
- 實測：`no_renovation` 冷啟動 104 ms、其餘 20–45 ms

### 刻意沒做

- 每日彙總快照表：現在即時算就夠快（<100 ms），等查詢變慢再說。
- 品質清單的批次操作（例如一次補座標）：目前只能看，不能改資料。

---

## 9. 批次任務

後台可以把批次工作排進佇列、看到執行結果與輸出，也可以設定「每 N 分鐘」
自動排一次。程式在 `backend/jobs/`、`backend/routers/admin_jobs.py` 與
`scripts/admin_job_worker.py`。

### 架構：一支獨立的 worker

```
瀏覽器 ──► /admin/jobs ──► API（只寫資料庫）
                                ▲
                                │ 每 5 秒 tick
                   worker 行程 ──┴──► subprocess（python -m scripts.xxx）
```

- **不用 cron**：到期時間存在 `wow.admin_job_schedule.next_run_at`，worker
  自己換算成待辦。停掉 worker 就等於停掉所有排程——這是刻意的，才不會出現
  「後台顯示已排程，但其實沒有東西在跑」。
- worker 自己是**常駐輪詢**：每 `ADMIN_JOB_TICK_SECONDS`（5 秒）看一次排程與
  待辦。只有這兩件事需要即時，其餘降頻避免每輪都寫資料庫：

  | 動作 | 頻率 | 設定 |
  |---|---|---|
  | 看排程、領任務 | 每 5 秒 | `ADMIN_JOB_TICK_SECONDS` |
  | 寫心跳（閒置時） | 每 30 秒 | `ADMIN_JOB_WORKER_HEARTBEAT_SECONDS` |
  | 收孤兒任務 | 每 60 秒 | `ADMIN_JOB_REAP_SECONDS` |
  | 清 30 天前紀錄 | 每 1 小時 | `ADMIN_JOB_PURGE_SECONDS` |

  執行中的任務仍由 runner 每 5 秒更新心跳與 log（`ADMIN_JOB_HEARTBEAT_SECONDS`），
  那是「即時輸出」需要的，不屬於降頻範圍。
- **不放在 uvicorn 裡**：部署重啟 uvicorn 時，排程迴圈與執行中的任務會一起
  被殺；`--reload` 或多 worker 還會有兩個排程器同時跑。代價是要多一個行程
  （目前由 systemd 的 `wow-worker.service` 常駐）。
- `runner` 欄位區分「該在哪台機器跑」。伺服器沒有 GPU／模型，所以
  `classify_*`、`detect_house_images` 之後要掛 `runner="windows"`，由
  <tailscale-ip> 上的 worker 領取；現在只有 `server`。

### 四張表

| 表 | 用途 |
|---|---|
| `wow.admin_job` | 每一次執行（手動、排程、前置觸發都一樣）；`params` 是排入時的參數快照 |
| `wow.admin_job_definition` | 任務目錄：模組、參數值、名稱、runner、逾時上限 |
| `wow.admin_job_edge` | 前置任務：`from_key` 完成且符合 `condition` 時排入 `to_key`（`to_key` 唯一） |
| `wow.admin_job_schedule` | 排程：`enabled`、`every_minutes`、`next_run_at` |
| `wow.admin_worker` | worker 心跳；超過 `ADMIN_JOB_OFFLINE_SECONDS` 視為離線 |

狀態：`pending` → `running` → `succeeded`／`failed`／`cancelled`。

`status IN ('pending','running')` 上有 **partial unique index**，所以同一個
任務同時只會有一筆在排隊或執行中——跨行程、跨機器都成立，不需要檔案鎖。
重複觸發時 API 回 `409`，排程撞上時則 `ON CONFLICT DO NOTHING` 直接跳過。

### 執行細節

- 子行程用 `python -m <module> …`，模組只能是 `scripts/` 底下有表頭的檔案；
  參數展開成 `--name value`，**不經過 shell**，也不會出現任意指令。
- 輸出（stdout＋stderr）只保留最後 `ADMIN_JOB_LOG_TAIL_LINES` 行、且不超過
  `ADMIN_JOB_LOG_TAIL_BYTES`；完整輸出留在各機器上。
- 執行中每 `ADMIN_JOB_HEARTBEAT_SECONDS` 更新一次心跳**與** `log_tail`，
  所以任務跑很久時畫面上看得到進度，worker 也不會被自己的收屍規則誤判。
- 取消：pending 直接標成 `cancelled`；running 標 `cancel_requested_at`，
  worker 每 2 秒檢查一次，送出 SIGTERM，等
  `ADMIN_JOB_CANCEL_GRACE_SECONDS` 還沒結束才 SIGKILL。
- 逾時：超過任務定義的 `timeout_seconds` 一樣走 SIGTERM → SIGKILL，標成
  `failed`（訊息「逾時」）。
- 收屍：`running` 但 worker 心跳過期（或 worker 不存在）的任務，下一次 tick
  標成 `failed`（訊息「worker 已離線，任務中斷」）。重啟 worker
  （`sudo systemctl restart wow-worker`）時，worker 會把手上那筆標成 `failed`
  （訊息「worker 停止」），不留孤兒。
- 已結束的紀錄保留 `ADMIN_JOB_RETENTION_DAYS`（30）天，由 worker 每輪清理。

### 排程的語意

有兩種型態，`kind` 決定哪一組欄位有值（DB 有 CHECK 約束保證只有一種）：

| kind | 欄位 | 意思 |
|---|---|---|
| `interval` | `every_minutes` | 每隔 N 分鐘 |
| `calendar` | `recurrence`（JSONB） | 指定月／日／時／分 |

`recurrence` 長這樣，空陣列代表「不限制」：

```json
{"months": [11], "days": [1], "hours": [3], "minutes": [0]}
```

等於「每年 11 月 1 日 03:00」。`hours`／`minutes` 不可以是空陣列（空的
「每個小時 × 每分鐘」等於每分鐘跑一次，一定是誤觸）。

- 時間**一律以台北時間解讀**（使用者填的是台灣時間），資料庫存 UTC。
- `日=31` 遇到小月自動跳過；`月=2 日=30` 這種永遠不會發生的組合，存檔時回
  `422`。驗證用的搜尋視窗是 1830 天（涵蓋 2/29 最壞要等四年的情況）。
- 計算只有一份：`backend/jobs/schedule.py` 的 `next_run()`。worker 推進與
  API 的「下次執行」預覽都呼叫它，不會有兩套規則。
- `interval` 推進用 `now() + every_minutes`，不是 `next_run_at + interval`：
  worker 停了三小時再開，不會補跑 36 次。
- 啟用時立刻算出下一次；`calendar` 若今天還沒到時間就是今天。
- 只處理屬於自己 `runner` 的任務；別台機器的排程照樣推進，不會卡在過期。
- 存檔前用 `POST /api/admin/jobs/schedule-preview` 算未來三次，畫面才能
  立刻發現「打錯日期」。規則算不出結果時回 `warning`，不是錯誤。

`JSONB` 欄位用 `none_as_null=True`：`interval` 時必須是 SQL `NULL`，而不是
JSON 的 `null`，否則 `recurrence IS NULL` 的 CHECK 會失敗。

### 前端

`app/admin/(console)/jobs/page.tsx` → `components/admin/AdminJobs.tsx`：

- 任務用**表格**呈現（任務／上次執行／排程／操作），不是卡片。窄螢幕
  橫向捲動，描述文字在 `sm` 以下隱藏。
- 「立即執行」先展開參數表單（預填任務設定值，可臨時改），確認後才排隊。
- 列上有兩顆按鈕：**排程**與**通知**，都在下一列展開同一個面板、直接切到
  對應頁籤（一次只開一個）。排程頁籤除了排程設定，還包含**前置任務**；
  通知頁籤是失敗通知收件人（標籤會顯示數量）。
- 指定時間是四列 chips（月 1–12、日 1–31、時 0–23、分 00–59），點「全部」
  等於不限制；時與分不可清空。
- 「下次執行」呼叫 preview API，輸入停下 400ms 才打（避免每點一個 chip
  就打一次）；算不出來顯示後端回來的 `warning`。
- 只有按下「儲存排程」才 `PATCH`；存檔成功才收起編輯器。
- 執行紀錄沿用列表，點「輸出」載入 `log_tail`。
- 只有存在 `pending`／`running` 的任務時才每 3 秒更新。

### 任務目錄（後台可新增）

可執行的東西由**程式碼的目錄**決定，任務（要跑哪一個、叫什麼名字、參數值）
由資料庫決定。

```
scripts/*.py（docstring 有 `---` YAML 表頭）
        │  backend/jobs/batches.py 用 ast 解析（不 import、不執行）
        ▼
   模組、runner、逾時上限、參數 schema
        ▲ 只能挑、只能填值
資料庫 admin_job_definition ── 參數值、名稱、說明、逾時、預設間隔、啟停
```

表頭長這樣（`scripts/demo_job.py` 就是範例）：

```yaml
---
label: 591 同步
runner: server
timeout_seconds: 3600
params:
  - name: limit
    label: 筆數上限
    type: int
    default: 20
    min: 1
    max: 500
---
```

- **表頭就是 opt-in**：`scripts/` 裡沒有表頭的檔案不會出現在後台；表頭壞掉
  的檔案會列在 `GET /api/admin/jobs/batches` 的 `problems`，不是默默消失。
- 參數型別只有 `str` / `int` / `float` / `bool` / `choice`。後台表單、命令列
  與 `--help` 都由同一段表頭產生，不會出現「畫面有欄位、程式不認得」。
- 批次程式用 `scripts.batch_params.load_params()` 取得參數：
  `config = load_params()`。
- `job_key` 是資料庫配發的**整數流水號**（`wow.admin_job_definition_key_seq`），
  建立後不可改；`wow.admin_job.job_key` 靠它對應歷史紀錄。模組也不可改，
  要換批次請建立新任務。畫面上一律顯示 `#<id>`。
- **參數快照**：排入佇列時把當下的參數寫進 `wow.admin_job.params`，之後改
  定義不影響已排隊或已完成的執行。
- **立即執行**可以先改參數，只影響那一次。
- 表頭改到與資料庫的值不相容時（例如參數改名），`params_error` 會有值：
  畫面顯示「請重新儲存」，`/run` 回 `409`，不會用猜的值硬跑。
- 停用（`enabled=false`）後：不出現執行按鈕、排程不會建立待辦。
- **刪除**：排程與前置邊會一起刪掉，歷史執行紀錄保留（列表顯示「已移除」）。

### 內建任務：資料庫備份

`scripts/backup_database.py` 是第一個實際使用的批次（示範任務之外），
用來取代「另外寫 cron」：

| 項目 | 內容 |
|---|---|
| `runner` | `server`（資料庫與 worker 同機） |
| 逾時 | 3600 秒 |
| 參數 | `keep_days`（預設 14）、`dry_run` |
| 輸出 | `wow_site/data/backups/wow-YYYYmmdd-HHMMSS.dump` |

- 格式是 `pg_dump --format=custom`（`-Fc`），可直接 `pg_restore`、也支援
  平行還原；`--no-owner --no-privileges` 讓 dump 不受原本 role 限制。
- 密碼只透過 `PGPASSWORD` 環境變數傳遞，**不進命令列**（`ps` 看不到）。
- 先寫 `.partial`，`pg_restore --list` 驗證 TOC 非空後才原子改名；失敗或
  取消會刪掉半成品，不會留下看似完整的壞檔。
- 執行前檢查 `pg_dump`／`pg_restore` 版本與磁碟空間（至少 512 MiB，或上次
  dump 的兩倍）。
- `log_tail` 會留下檔名、大小、TOC 項數、耗時與 sha256；要核對檔案時不必
  另外登入主機算。
- 保留策略以**檔名時間**判斷，最新一份一律不刪（避免時鐘誤差把備份清空）。

**部署後在後台建立任務**（定義是資料庫資料，DEV／PROD 各建一次），
建議排程 `calendar` 每天 03:00，並在通知設定加入收件人。

> dump 內含會員個資與 session。目錄 `700`、檔案 `600`、不進版控、不提供
> 下載。**離機副本尚未實作**（見 `docs/ops/deployment.md` 的待辦）。

### 內建任務：來源資料同步

`scripts/sync_source_data.py` 把 DEV 鏡像的 17 張表（`lateterm`／`app`／
`rentdezhun` 與 5 張 `wow` 衍生表）整批覆蓋到 PROD，用來取代原本的 cron
（`wow-sync-source.sh`）。

| 項目 | 內容 |
|---|---|
| `runner` | `server` |
| 逾時 | 7200 秒（圖片落後時要整批補，1800 秒會不夠） |
| 參數 | `source_env`、`target_env`（留空 = 本機 `.env`）、`backup`（預設開）、`backup_dir`、`workdir`、`dump_only`、`sync_images`（預設開）、`image_transfers`（預設 8）、`dry_run` |
| `danger` | `true`：會 TRUNCATE 並覆蓋 17 張表 |
| 輸出 | 來源／目標／載入後筆數；目標備份路徑；圖片待傳張數與驗證結果 |

- 作法是 `TRUNCATE` + `pg_dump --data-only`，**不動 DDL**，索引與 grant 都保留。
- 匯出前後會驗證來源表、dump 內容與目標表都存在；任何一步缺少就中止，
  不會先清空目標。
- 載入後呼叫 `gin_clean_pending_list()`，避免 `wow.place` 的 trigram 索引因為
  COPY 進 pending list 而讓查詢退回 Seq Scan。
- **圖片一起同步**：DB 筆數比對通過後，把來源 SeaweedFS 的 `rental-images`
  增量複製到本機（只新增與覆蓋，不刪除）。來源端點讀 `source.env` 的
  `S3_ENDPOINT`；沒設定就中止，不會退回猜測。只同步 DB 時關掉 `sync_images`。
- 建議排程 `calendar` 每天 04:00；也可以在「立即執行」勾 `dump_only` 先看筆數，
  或勾 `dry_run` 跑完整流程但完全不寫入。

### 前置任務

關係設定在**被觸發的任務**身上：在 B 的排程面板選「A／成功後」，代表 A
完成且符合條件時把 B 排進佇列。

```
A 完成 ──► 比對 admin_job_edge.condition
             ├─ success：只在 succeeded
             ├─ failure：只在 failed
             └─ always ：succeeded／failed 都算（cancelled 一律不觸發）
           └─► enqueue(B)，帶 B 自己的參數快照、triggered_by_job_id、chain_depth+1
```

- **每個任務最多一個前置**（`uq_admin_job_edge_to` 唯一約束）；A 仍可同時
  觸發多個後續（A → B、C），彼此平行、不保證順序，可以用不同的 runner。
- **防護**：設定時從自己往後走訪整張圖，循環與「以自己為前置」直接 `422`；
  來源必須還在目錄裡。
- B 已經在排隊或執行中時，`ON CONFLICT DO NOTHING` 讓它直接跳過（記 log），
  不會重複排兩筆。
- 鏈長上限 20 層（`CHAIN_MAX_DEPTH`），超過停止並記 log。
- 前置被停用、參數與表頭不符、或已被移除：跳過並記 log，不影響 A 的結果。
- 歷史紀錄可以從 `triggered_by_job_id` 看出「B 是被哪一筆 A 觸發的」。
  有 `pending`／`running` 的執行時擋下（409），要先取消。
  稽核 `admin.job.definition.delete` 會把被刪掉的完整設定寫進 `detail`，
  要救回來有依據。
- 目錄變更（新增／編輯／停用／刪除）只有 `admin:manage`（超級管理員）能做，
  並寫 `admin.job.definition.*` 稽核。

### 沒有 worker 時不能執行

- `POST /api/admin/jobs/{key}/run` 會先檢查「該 `runner` 有沒有在線 worker」
  （心跳 ≤ `ADMIN_JOB_OFFLINE_SECONDS`），沒有就回 `409`：
  「目前沒有在線的 server worker，無法執行」。
- 前端對應的「執行」按鈕同時變灰，並在列上寫「需要 server worker 在線」。
- **取消與排程存檔不擋**：取消只是標記，排程是設定，兩者都不需要 worker。

### 失敗通知

每個任務各自一份收件人（`wow.admin_job_notification`，`job_key` 對
`admin_job_definition` 設 `ON DELETE CASCADE`，任務刪掉時一起消失）。

- **只在 `failed` 時寄**（成功、取消都不寄），主旨
  `[WOW] 批次任務失敗：<任務名稱>`
- 內容：任務、腳本、執行機器、exit code、原因、開始／結束時間、log 尾端 20 行、
  後台連結（`ADMIN_BASE_URL`）
- **冷卻**：同一個任務寄過一次後，冷卻時間內不再寄，避免每 5 分鐘失敗一次
  的排程把信箱灌爆。
  - 全域預設 `ADMIN_JOB_ALERT_COOLDOWN_MINUTES`（30 分鐘）
  - 每個任務可以在通知頁籤覆寫（`alert_cooldown_minutes`，`0` = 每次都寄，
    空白 = 跟隨全域）
  - 冷卻以任務為單位，存在 worker 行程記憶體（重啟後歸零，可接受）
- **寄送結果會寫回 `wow.admin_job`**（`alert_sent_at` 成功、`alert_error` 失敗，
  後台列表直接顯示「已通知 22:29」或「通知寄送失敗」），不必翻 worker log
- 沒收件人、SMTP 未設定、寄信失敗 → 都只記 log，**不影響任務結果**
- 後台列表的 `smtp_configured=false` 會顯示「SMTP 未設定，通知不會寄出」
- 收件人由 `job:run`（operator／super_admin）管理，變更寫
  `admin.job.notification.add` / `.toggle` / `.remove` 稽核

### 安全

- 任務目錄是白名單：API 只接受 `scripts/` 底下**帶表頭**的模組，且參數值
  必須符合表頭宣告，未知的一律 `422`，不會被拼成指令。
- worker 必須明確設定 `ADMIN_JOB_WORKER_ENABLED=true` 才會啟動。本機的
  `.env` 若指向正式 DB，一不注意就會把正式環境的任務拉到自己電腦上跑。
- 手動執行、取消、改排程、改目錄都寫 `wow.admin_audit_log`
  （`admin.job.run`／`admin.job.cancel`／`admin.job.schedule`／
  `admin.job.definition.create`／`.update`，含修改前後）。
- `POST`／`PATCH` 都經過 `require_trusted_origin`。

### 啟動與部署

正式站由 systemd 管理（`wow-worker.service`），不需要手動開視窗：

```bash
sudo systemctl restart wow-worker
journalctl -u wow-worker -f
```

本機開發時：

```bash
# 只跑一輪（驗證用）
uv run python -m scripts.admin_job_worker --once

# 常駐
ADMIN_JOB_WORKER_ENABLED=true uv run python -m scripts.admin_job_worker
```

**每次部署都要重啟 worker**，否則它會繼續跑舊程式碼。worker 不在線時，
後台會顯示「沒有 worker 在線：任務會排隊，但不會執行」，排隊中的任務不會
遺失。完整的部署流程見 [正式站維運手冊](../ops/deployment.md)。

### 刻意沒做

- Windows（GPU）runner 的 worker：等 <tailscale-ip> 那邊可以放一支常駐行程。
- 任務參數（`params` 欄位已留，但目錄裡的 demo 任務不需要）。
- 刪除任務：用「停用」取代，避免歷史紀錄找不到名稱。

---

## 10. 管理員管理、密碼生命週期與稽核

### 管理員管理（`/admin/admins`，`admin:manage`）

| 操作 | 說明 |
|---|---|
| 列出帳號 | Email、名稱、角色、狀態、最後登入、密碼狀態 |
| 建立帳號 | **系統產生 20 碼一次性密碼**，只在回應裡顯示一次 |
| 改角色 | 會撤銷該帳號所有 session，新權限立即生效 |
| 停用／啟用 | 停用會撤銷 session；不可停用最後一位 `super_admin` |
| 重設密碼 | 產生新的一次性密碼，並撤銷該帳號所有 session |
| 強制變更 | 不換密碼，只要求對方下次登入先改 |

密碼本身只存 Argon2id 雜湊；一次性密碼**沒有**存明文，沒抄下來就只能再重設一次。

一次性密碼使用 `secrets` 產生，字元集刻意去掉 `0/O`、`1/l/I` 等等容易看錯的字元。

### 密碼生命週期

`wow.admin_users` 上有兩欄：

| 欄位 | 意思 |
|---|---|
| `must_change_password` | 新帳號、被重設、被強制變更時為 true |
| `password_expires_at` | 到期後同樣只能改密碼（`ADMIN_PASSWORD_TTL_DAYS`，預設 90 天） |

- 兩者共用同一條路徑：**登入可以成功，但後台其他 API 一律 403**
  （`require_permission` 檢查，不是只有前端導頁）。
- 唯一的出口是 `/admin/change-password`：驗證目前密碼 → 新密碼（≥12、不可與目前相同）。
- 改完會清掉旗標、把到期日往後推，並**撤銷其他裝置**的 session（目前這台保留）。
- 登入頁與 `AdminGate` 都會把需要改密碼的人導到那一頁。
- 剩 14 天內到期時，管理員列表會顯示「N 天後過期」（只是提示，不擋）。

### 稽核紀錄（`/admin/audit`，`audit:view`）

- 篩選：動作、管理員、起訖日期；分頁每頁 50 筆
- **預設排除 `admin.login.success`**（每次登入都一筆，不濾會蓋掉真正的事件），
  需要時用「包含登入成功」打開
- 顯示 IP；`detail` 可展開，內容是 JSON
- 只讀，不提供刪除

`admin_id`（稽核的「誰」）記的是**做這件事的人**：

- 後台操作 → 操作者；被操作的對象放在 `detail.target_email`
- CLI 沒有操作者 → 退回被操作的帳號（`detail.actor = "cli"`）
- 系統（例如登入失敗但帳號不存在）→ `admin_id` 為 NULL，畫面顯示「系統／CLI」

### 搜尋頁輪播（`/admin/promos`，`promo:manage`）

- 外框比例：**手機版跟著目前這張圖的實際比例**（前端讀 `naturalWidth／naturalHeight`，
  寬度最多 100%、高度最多 65vh）；**電腦版**在側欄固定直式 9:16（建議 1080×1920），
  換圖時版面才不會跳，比例不同的圖整張顯示、四周用同一張圖的模糊放大版補滿
- 顯示在搜尋頁篩選條件下方，每 5 秒換一張；滑鼠移上去或鍵盤聚焦時暫停，
  系統設定「減少動態效果」時不自動換
- 只播「啟用且在刊登期間內」的圖，最多 10 張，依後台排序
- 圖片 JPEG／PNG／WebP、5 MB 以內，後端用 Pillow 檢查實際內容；存在物件儲存
  `promo/<uuid>.<ext>`，資料表 `wow.promo_slide` 只存 key
- **可以不上傳圖片，只填外部網址**：後端抓對方網頁的 `og:image`／`og:title`／
  `og:description`（`backend/integrations/link_preview.py`），把圖存一份到物件儲存，
  對方之後換圖或下架都不影響。標題留空就用對方的標題；抓不到圖時
  `storage_key` 為 NULL，前台顯示文字卡片（標題、說明、網域）。直接貼圖片網址也可以
- 抓網址的 SSRF 防護：只接受 http(s) 與 80／443、不走 proxy；每次連線（含轉址）
  都先查 DNS，任一筆不是公開位址就拒絕，並直接連到檢查過的 IP（防 DNS rebinding）；
  轉址最多 3 次、網頁 1 MB、圖片 5 MB、整體 10 秒逾時
- 連結只接受站內路徑（`/` 開頭）或 http(s)；外部連結另開分頁並加 `rel="sponsored"`
- 標題可以留空；圖片的替代文字、圓點按鈕與後台列表改用網域，再沒有就叫「推薦活動」
  （`promoLabel()`），讀螢幕軟體的使用者才知道連結會去哪
- 圖片不能直接替換：新增一張再刪掉舊的，舊檔會一起從物件儲存清掉
- 稽核動作：`admin.promo.create`／`update`／`reorder`／`delete`
- 名稱刻意避開 `ad`／`banner`，以免被廣告阻擋外掛藏起來

### 前端

```
app/admin/(console)/admins       管理員管理（表格＋新增／改角色／重設／強制變更）
app/admin/(console)/audit        稽核紀錄（篩選＋分頁＋展開 detail）
app/admin/(console)/promos       搜尋頁輪播（新增／編輯／排序／啟停／刪除）
app/admin/change-password        強制改密碼（不套 AdminGate，避免轉導迴圈）
```

---

## 11. 尚未處理

- **worker 改用 LISTEN/NOTIFY**：目前按「執行」最多要等 5 秒。可以讓 API
  發 `NOTIFY admin_job_new`、worker 收到就立刻醒來，輪詢降成保底（30 秒）。
  缺點是 worker 要多一條長連線、程式稍複雜；目前規模還不值得，先記著。

- **反向代理的來源 IP**：目前直接用 `request.client.host`；部署在 nginx 後面
  時要改讀信任的 `X-Forwarded-For`，否則限流與稽核的 IP 都是代理位址。
- **2FA（TOTP）**：尚未實作。
- **管理員管理頁面／稽核頁面**：Phase 1 只有 API 與 CLI；畫面之後再做。
- **角色變更的即時通知**：目前靠撤銷 session，使用者下一個請求就會被擋。
