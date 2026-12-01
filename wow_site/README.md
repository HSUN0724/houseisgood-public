# WOW 挖屋

FastAPI + SQLAlchemy 後端，Next.js 前端。房源瀏覽與圖片物件偵測。

## 分層（後端 `backend/`）

```
routers/      HTTP 介面，只負責請求與回應
deps.py       依賴組裝：建立 Session 並注入 repository / service
services/     商業邏輯與交易邊界（@Transactional）
repositories/ 資料存取，接收顯式傳入的 Session
models/       SQLAlchemy ORM 模型（共用 persistence/db/base.py 的 Base）
schemas/      Pydantic 回應模型
persistence/db/  Engine、SessionLocal、Base、交易裝飾器
persistence/storage/  物件儲存（SeaweedFS；圖片位元組）
utils/        純函式工具（如 591 圖片網址轉換）
```

Session 由 `deps.get_session` 以請求為單位建立，並顯式傳入 repository 與
service，不使用全域狀態。

### 通用請求流程

下圖為**所有功能通用**的分層與請求流程（`<feature>` 為佔位）。`schemas` 為 HTTP
邊界契約、`models` 為 ORM，兩者位置一併標出；交易邊界在 service。

**ASCII**

```
┌───────────────────────────────────────────────┐
│ 前端 (Next.js)  任一頁面/功能                   │
│   ──HTTP /api/<feature>/…──▶（rewrites 代理）    │
└───────────────────────────────────────────────┘
                    │ JSON / cookie
                    ▼
┌───────────────────────────────────────────────┐
│ routers/<feature>.py                            │
│   @router.<method>("/<path>", response_model=XxxResponse)        │
│   handler(payload: XxxRequest) ─Depends─▶ get_xxx_service        │
└───────────────────────────────────────────────┘
   ▲ schemas/<feature>.py：XxxRequest/Query（入）· XxxResponse（出）
                    ▼
┌───────────────────────────────────────────────┐
│ deps.py                                         │
│   get_session() → Session（每請求一個）          │
│   get_xxx_service() → XxxService(XxxRepository, SqlAlchemyUnitOfWork) │
└───────────────────────────────────────────────┘
                    ▼
┌───────────────────────────────────────────────┐
│ services/<feature>_service.py  XxxService.method()  @Transactional │
│   └─ XxxRepository.<method>()                   │
└───────────────────────────────────────────────┘
                    ▼
┌───────────────────────────────────────────────┐
│ repositories/<feature>_repository.py（+ protocols.py）│
└───────────────────────────────────────────────┘
                    ▼
┌───────────────────────────────────────────────┐
│ persistence/db/  engine/SessionLocal · UoW · @Transactional      │
└───────────────────────────────────────────────┘
                    ▼
┌───────────────────────────────────────────────┐
│ models/<feature>.py (ORM) → 資料表              │
└───────────────────────────────────────────────┘
                    ▼
            Database（PostgreSQL · wow schema）
```

**Mermaid**

```mermaid
flowchart TB
  subgraph FE["前端 (Next.js)"]
    UI["頁面 / 功能"]
  end

  subgraph R["routers/<feature>.py"]
    RT["@router.<method>('/<path>')<br/>handler(XxxRequest)"]
  end

  subgraph SCH["schemas/<feature>.py"]
    SIN["XxxRequest / XxxQuery（入）"]
    SOUT["XxxResponse（出）"]
  end

  subgraph D["deps.py"]
    GS["get_session() → Session"]
    GX["get_xxx_service()"]
  end

  subgraph SVC["services/<feature>_service.py"]
    SV["XxxService.method() @Transactional"]
  end

  subgraph REPO["repositories/ (+ protocols.py)"]
    RP["XxxRepository"]
  end

  subgraph DBL["persistence/db/"]
    ENG["engine / SessionLocal"]
    UOW["SqlAlchemyUnitOfWork"]
    TX["@Transactional"]
  end

  subgraph M["models/<feature>.py (ORM)"]
    MD[("資料表")]
  end

  DB[("Database<br/>PostgreSQL · wow schema")]

  UI -->|"HTTP /api/<feature>/…"| RT
  RT -.->|"驗證輸入"| SIN
  RT --> GX
  GX --> GS
  GX --> SV
  SV --> RP
  SV -.-> TX
  TX --> UOW
  RP --> ENG
  ENG --> MD
  MD --> DB
  RT -.->|"回傳"| SOUT
  SOUT --> UI
```

**功能 → 對應檔案**

| feature | router | service | repository | models | schemas |
|---|---|---|---|---|---|
| search | `routers/search.py` | `SearchService` | `ListingRepository` | `Listing`（`lateterm`） | `SearchRequest` / `SearchResponse` |
| detection | `routers/detection.py` | `DetectionService` | `HouseRepository`（取圖） | — | `AnalyzeRequest` / `AnalyzeResponse` |
| auth（規劃） | `routers/auth.py` | `AuthService` | `UserRepository` / `SessionRepository` | `User` / `Session` | `LoginRequest` / `LoginResponse` |

**重點**

- `schemas` 只出現在 HTTP 邊界；`models`（ORM）只出現在 repository/db 邊界。
- `deps.py` 是唯一把「Session → repository → service → UoW」串起來的地方；
  service 不 import SQLAlchemy（只依賴 `UnitOfWork` Protocol）。
- 交易邊界在 service（`@Transactional` → `uow.commit()` / `rollback()`）。
- **變體**：`detection` 的 service 主要用記憶體中的模型 registry（`get_registry()`），
  不是 DB 寫入路徑，但共用 `deps` / `schemas` 與 repository 取圖。

> 這種圖在軟體工程裡稱為**分層架構圖（Layered Architecture Diagram）**；若強調
> 「一個請求依序流經各層」，更精確是**循序圖（UML Sequence Diagram）**。

## 環境需求

- Python 3.11 以上、Node.js 20 以上。
- PostgreSQL（需含 PostGIS），schema 為 `wow`；連線資訊以環境變數 `DATABASE_URL`
  提供，例如：

  ```
  DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:5432/wow"
  ```

  密碼中的特殊字元需 URL 編碼（`@` → `%40`）。建表見
  「資料庫遷移（Alembic）」，搜尋資料同步見「搜尋資料同步」。

## 安裝與啟動

後端：

```bash
uv sync
uv run uvicorn backend.main:app --reload
```

以上**不含偵測功能**（未安裝 detection extra）：`GET /api/detection/models` 會回
`available: false`，其餘功能照常。要啟用偵測：

```bash
uv run --extra detection uvicorn backend.main:app --reload
```

前端（另開一個終端）：

```bash
cd frontend
npm install
npm run dev
```

前端開發伺服器位於 http://localhost:3000，為「WOW 挖屋」介面（Next.js）。它透過
`next.config.ts` 的 `rewrites` 把 `/api` 代理到後端（預設 http://127.0.0.1:8000），
因此後端不需設定 CORS。後端若在其他位置，設定 `API_PROXY_TARGET`：

```bash
API_PROXY_TARGET="http://192.168.1.10:8000" npm run dev
```

地圖搜尋需要 Google Maps JavaScript API key，寫在 `frontend/.env.local`：

```bash
NEXT_PUBLIC_GOOGLE_MAPS_API_KEY=<key>
```

需在 GCP 為該 key 啟用 **Maps JavaScript API**（含 `marker` library）與
**Places API (New)**（含 `places` library），並確認有 billing。前者供搜尋頁地圖，
後者供詳細頁的「周邊生活機能」Nearby Search；未設定時地圖只會顯示載入失敗訊息。
`NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` 已不再被前端使用（舊版詳情頁 Embed Map）。

「周邊生活機能」的 YouBike 分類來自 `GET /api/youbike`：後端合併臺北市與新北市的
開放資料，快取 60 秒，不佔 Places 額度。新北市來源每 5 分鐘更新一次。
面板開啟時每 5 分鐘背景更新一次；使用者也可按「重新整理」（同一房源每分鐘最多一次），
畫面會顯示來源資料時間。其他分類才是 Places Nearby Search。

詳細頁地圖的「顯示嫌惡設施」圖層使用 `NIMBY/` 資料夾的雙北開放資料
（加油站/加氣站、殯葬設施、焚化廠、廢棄物處理場、消防分隊、宗教團體、醫院）。
`imported/` 是臺北市既有資料，`geocoded/` 是已有座標的檔案，`raw/` 沒有座標：

```bash
uv run python scripts/geocode_nimby.py   # 地址 → 經緯度（啟用 scripts/nominatim.yml）
uv run python scripts/build_nimby.py     # 產生 frontend/data/nimby.json
```

前端直接載入 JSON、不呼叫任何 API。宗教團體資料會自動讀取 NIMBY 資料夾上層的
`臺北市已立案宗教團體點位資料.csv`。無法可靠定位的描述性地址（例如「某路巷內」）
會跳過並印出。

前端圖層的資料改由資料庫提供：

```bash
uv run alembic upgrade head          # 建立 wow.nimby（第一次）
uv run python scripts/load_nimby.py  # 整表替換 wow.nimby
```

`GET /api/nimby` 一次回傳全部點位（約 800 筆），前端打開「顯示嫌惡設施」時才抓、
之後共用快取；`frontend/data/nimby.json` 只當 build 產物與 loader 的輸入。

AI 助手另可透過 `nearby_nimby` 工具查詢房源周邊（直線距離）或行政區內
（依設施地址比對）的嫌惡設施，並可一次查多個類別。

> 前端首頁即搜尋結果（`POST /api/search`）；`/search` 另提供地圖檢視。
> 圖片偵測目前僅有後端 API，前端尚未接上偵測 UI。

API 文件位於 http://127.0.0.1:8000/docs，另見 [`docs/api/wow-site-api.md`](../docs/api/wow-site-api.md)。

## 設定

複製 `.env.example` 為 `.env` 後依環境調整；未設定時皆使用
`backend/config/settings.py` 的預設值（例如 `DATABASE_URL`、`LOG_LEVEL`、
`LOG_FORMAT`、`DETECTION_MODEL_DIR`、`DETECTION_DEVICE`、`DETECTION_MAX_LOADED_MODELS`、
`S3_ENDPOINT`、`S3_BUCKET`、`S3_PUBLIC_URL`）。

> 房源圖片由 SeaweedFS 提供，`S3_ENDPOINT`／`S3_ACCESS_KEY_ID`／`S3_SECRET_ACCESS_KEY`
> 未設定時會退回預設的 `http://localhost:8333`，網站上的圖片將連不到（見「圖片物件
> 儲存」）。

## 日誌（Logging）

後端以 [`structlog`](https://www.structlog.org/) 輸出結構化日誌，集中設定於
`backend/config/logging.py` 的 `configure_logging()`，並由 `backend/main.py` 於匯入
時呼叫一次：

```python
configure_logging(level=settings.log_level, log_format=settings.log_format)
```

### 格式與等級

| 設定（環境變數） | 值 | 預設 | 說明 |
|---|---|---|---|
| `LOG_FORMAT` | `console` / `json` | `console` | `console`：彩色、人類可讀；`json`：每筆事件一行 JSON，可直接送 CloudWatch 以結構化欄位查詢 |
| `LOG_LEVEL` | 如 `DEBUG` / `INFO` / `WARNING` | `INFO` | 無效值會 fallback 為 `INFO` |

```bash
LOG_FORMAT=json LOG_LEVEL=INFO uv run uvicorn backend.main:app --reload
```

- 全部輸出到 **stderr**（`logging.StreamHandler(sys.stderr)`）。
- 以 **stdlib bridge** 讓 uvicorn（`uvicorn` / `uvicorn.error` / `uvicorn.access`）
  與 SQLAlchemy 的標準 logging 也走同一條管線：由 root logger 統一處理，uvicorn
  自身的 handler 會被清空並 `propagate` 到 root，避免重複輸出。

### 用法

以關鍵字引數帶結構化欄位，事件名稱採點分命名：

```python
import structlog

logger = structlog.get_logger("main")
logger.info("detection.inference", model_id="yolo26m", inference_ms=214.3, box_count=2)
```

### 請求層日誌

`backend/main.py` 的 `logging_middleware`（`@app.middleware("http")`）：

- 由請求標頭 `X-Request-ID` 或 `uuid.uuid4().hex` 產生 `request_id`。
- 以 `structlog.contextvars.bind_contextvars(request_id=...)` 綁定，**同一請求的
  所有日誌會自動帶上 `request_id`**；請求結束時清除。
- 每個請求記一筆請求日誌：`method`、`path`、`status`、`duration_ms`。

> 目前日誌集中在 HTTP 中介層與偵測模組；service／repository 尚未加日誌。

## 資料庫遷移（Alembic）

後端的正式資料目標為 PostgreSQL（`wow` schema），資料表以 Alembic 管理。設定位於
`wow_site/alembic/`，版本表為 `wow.alembic_version`（與爬蟲專案的
`lateterm.alembic_version` 各自獨立）。結構說明見
[`../docs/db/wow-site-db.md`](../docs/db/wow-site-db.md)。

```bash
cd wow_site
# 需先設定 DATABASE_URL，例如：
#   postgresql+psycopg://<user>:<password>@<host>:5432/wow

uv run alembic upgrade head         # 套用全部 migration
uv run alembic downgrade -1         # 回退一個版本
uv run alembic current              # 目前版本
uv run alembic upgrade head --sql   # 只輸出 SQL（離線，不連線資料庫）
```

新增版本：

```bash
uv run alembic revision -m "說明" --autogenerate
```

每日的 `scripts/run_sync_591.cmd`（工作排程器用）會同步資料並跑 591 家具推論，
但**不會**套用 migration；部署新版本或改動 schema 後，仍要手動
`uv run alembic upgrade head`。

`wow.mrt_station.location` 為 PostGIS 的 `geography(Point, 4326)`，因此資料庫需安裝
PostGIS。本專案資料庫的 PostGIS 位於 `lateterm` schema（不在預設 `search_path`），
`alembic/env.py` 會在套用 migration 前查出 extension 所在 schema 並加入連線的
`search_path`——不需搬動 extension，migration 也不必硬編碼 schema 名稱。

> 離線模式（`--sql`）產出的 SQL 不含這段設定；使用時請自行確保 PostGIS 位於
> `search_path`。

> `wow` schema 的資料表由 Alembic 建立；搜尋與房源列表直接唯讀
> `lateterm`／`app`，後端只寫入會員、收藏、助手與房東房源。

## 端點

| 方法 | 路徑                    | 參數與說明                                             |
| ---- | ----------------------- | ------------------------------------------------------ |
| POST | `/api/search`           | 搜尋與分頁（見 `docs/api/wow-site-api.md`）             |
| GET  | `/api/detection/models` | 可用偵測模型清單                                        |
| POST | `/api/detection/analyze` | `{ house_id, sort_order, model_id?, conf }` → 圖片物件偵測 |

完整 API 文件見 [`docs/api/wow-site-api.md`](../docs/api/wow-site-api.md)。

## 圖片偵測

後端提供圖片物件偵測 API（`/api/detection/*`）。**目前前端尚未接上偵測 UI**，
請以 API 使用（見上方端點與 API 文件）。

### 安裝

```bash
uv sync --extra detection      # 全部後端（YOLO-World／SigLIP 2／Laya）
uv sync --extra detection-yolo # 只跑 YOLO 批次偵測（建議）
```

### 批次偵測（全庫 11 萬張）

```
uv run python scripts/detect_house_images.py --show-model          # 確認類別對照
uv run python scripts/detect_house_images.py --run-name yolo26m_c025 --limit 300
uv run python scripts/detect_house_images.py --run-name yolo26m_c025 --no-project
uv run python scripts/detect_house_images.py --run-name yolo26m_c025 --project-only
uv run python scripts/export_detection_matrix.py --run-name yolo26m_c025  # Excel
```

結果寫入 `wow.image_detection`（每張圖，續跑檢查點），投影到
`wow.house_facility`（`source = 'vision'`）。中斷後重下同一條指令即續跑；
調門檻只要重跑 `--project-only`。完整說明見
[`docs/design/detection.md`](../docs/design/detection.md)。

### 權重檔

預設目錄為 `data/models/`（在 AWS 上同樣成立）。開發機通常把權重放外接碟，
於 `.env` 設定：

```env
DETECTION_MODEL_DIR="/path/to/models/"
```

#### 從 SeaweedFS 下載

四個模型檔（YOLO、裝潢等級、乾濕分離、NSFW）放在 SeaweedFS 的獨立 bucket
`wow-models`（nginx 不代理，不經網站對外）。新機器或清空 `data/models/` 後執行：

```bash
cd wow_site
uv run python -m scripts.fetch_models           # 只補缺少或 sha256 不符的
uv run python -m scripts.fetch_models --force   # 四個檔全部重新下載
```

- 連線沿用 `.env` 的 `S3_ENDPOINT`／`S3_ACCESS_KEY_ID`／`S3_SECRET_ACCESS_KEY`。
- 下載目的地是 `DETECTION_MODEL_DIR`（預設 `data/models/`），檔名與原本相同，
  既有程式不需要改任何設定。
- 每個檔案下載後會驗 sha256；失敗時不會覆蓋原本可用的檔案，四個檔會逐一嘗試，
  最後 exit code 非 0 表示有檔案沒抓成功。
- 換權重時：更新 `backend/persistence/storage/models.py` 的 `ARTIFACTS`
  （sha256／size）→ 把新檔上傳到對應 key → 再跑一次 `--force`。

YOLO-World 系列需要 CLIP 文字編碼器（`ViT-B/32`）。ultralytics 預設會把它
下載到它自己的 `weights_dir/clip`（在開發機常因相對路徑而落到 `wow_site/weights/clip/`）；
本專案在載入 YOLO-World 前會把該路徑改到 `DETECTION_MODEL_DIR/clip`，
因此預設即為 `data/models/clip/ViT-B-32.pt`，與 YOLO 權重放在一起。

`GET /api/detection/models` 只會列出權重檔實際存在的模型；未安裝偵測相依或
目錄不存在時，服務照常啟動（優雅降級）。

### 換模型

- **同家族換權重**：改 `backend/detection/catalog.py` 的 `DEFAULT_CATALOG` 一筆。
- **換框架（ONNX / OpenVINO…）**：實作 `backend/detection/base.py` 的 `Detector`
 協定，並在 `backend/detection/backends/__init__.py` 的 `BACKENDS` 註冊一行。

推論以全域鎖序列化（ultralytics 的 predictor 非執行緒安全、MPS 併發會崩潰）；
吞吐擴展靠多 worker 程序，而非多執行緒。

### SigLIP 2 全圖分類（是否含窗）

`siglip2-base` 使用 `google/siglip2-base-patch16-224` 判斷**整張照片是否包含窗戶**。
SigLIP 2 是圖文對齊編碼器，**不做定位**：達門檻時回傳一個涵蓋全圖的框
（`box = (0, 0, W, H)`），未達門檻回空清單，因此可與 YOLO-World 並列比較，
但框代表「全圖判定」而非物件位置。

- 權重為 Hugging Face 模型目錄，放在 `DETECTION_MODEL_DIR` 底下：
  ```bash
  uv run hf download google/siglip2-base-patch16-224 \
    --local-dir data/models/siglip2-base-patch16-224
  ```
- 分類提示（正/負候選、模板）寫在
  `backend/detection/backends/siglip2_backend.py` 的 `PRESENCE_LABELS`，可依實際
  資料調整。此 checkpoint 的 logit 含很負的 `logit_bias`，單一 prompt 的
  sigmoid 恆接近 0，故採「正 vs 負」的相對 softmax 當分數。
- 分數校準對 prompt 敏感，建議以實際標註資料調整 `PRESENCE_LABELS` 與信心門檻
  （0.5 是合理起點）。

### Laya Vision 全圖分類（是否含窗）

`laya-vision` 使用 `thaitea/laya-vision`（201M 非生成式決策 VLM）以是非題
（`noul`）判斷**整張照片是否包含窗戶**，回傳校準過的機率。與 SigLIP 2 一樣
**不做定位**：達門檻時回傳涵蓋全圖的框（`box = (0, 0, W, H)`），未達門檻回空清單。

- 權重為 Hugging Face checkpoint 目錄，放在 `DETECTION_MODEL_DIR` 底下：
  ```bash
  uv run hf download thaitea/laya-vision \
    --local-dir data/models/laya-vision
  ```
- 問句寫在 `backend/detection/backends/laya_backend.py` 的 `QUESTIONS`，可調整。
- 機率校準對領域敏感；建議以自家標註資料用官方 `agent.calibrate` 重新擬合溫度再定門檻。
- **限制**：僅英文、一次一張圖且縮成單一 512px tile；**只給「有無」，不支援計數或定位**。
  若要數窗戶數量或要框，請用 YOLO-World（框數即數量）。
- ⚠️ **授權**：程式 Apache-2.0，但**權重為 CC BY-NC-SA 4.0（非商用）**；商用環境請改用 SigLIP 2。

### 部署到 AWS

純路徑驅動設計，三種形態皆可：容器（權重烤進 image）、EC2（權重放 EBS 以
env 指路徑）、Lambda 容器映像（建議預設模型用 nano）。

- Linux 上 torch 已釘 CPU-only wheel（見 `pyproject.toml` 的 `pytorch-cpu`
  index），避免預設 CUDA 版把 image 撐到 2.5–3GB。
- 記憶體估算：每 worker ≈ torch 執行期 300–500MB + 常駐模型 100–400MB。
  `DETECTION_MAX_LOADED_MODELS` 預設 5，五個模型全駐留約 1.3GB；
  **≤2GB 記憶體機型請設回 2**。
- 後端會主動外連抓 591 圖片，私有子網需 NAT Gateway。

### 系統相依（headless Linux）

`ultralytics` 依賴 `opencv-python`，其 `import cv2` 需要 OpenGL 函式庫，
Ubuntu 乾淨環境預設沒有，會拋 `ImportError: libGL.so.1: cannot open
shared object file`。在 EC2 上先安裝：

```bash
sudo apt-get update
sudo apt-get install -y libgl1 libglib2.0-0 libsm6 libxext6
```

（`libgl1` 提供 `libGL.so.1`；`libglib2.0-0`、`libsm6`、`libxext6` 是裝完
後常接著缺的第二批。未來容器化時 Dockerfile 需包含同一組 apt 套件。）

### systemd

本專案已有正式的 unit 檔，放在 [`deploy/systemd/`](./deploy/systemd/)：

| Unit | 程序 |
|---|---|
| `wow-backend.service` | `uvicorn backend.main:app --host 0.0.0.0 --port 8000` |
| `wow-frontend.service` | `next start -H 0.0.0.0 -p 3000` |
| `wow-worker.service` | `python -m scripts.admin_job_worker` |

後端入口為 `backend.main:app`；權重檔由 `DETECTION_MODEL_DIR` 指路，未放置時
偵測功能會優雅降級（`GET /api/detection/models` 回 `available: false`），其他
功能不受影響。

安裝與切換步驟見 [`deploy/systemd/README.md`](./deploy/systemd/README.md)，
日常部署與故障排除見 [`docs/ops/deployment.md`](../docs/ops/deployment.md)。

## 前端結構

```
frontend/
  next.config.mjs   /api → 後端的 rewrites 代理
  app/              Next.js App Router（首頁搜尋、`/search` 地圖、`/landlord`）
  components/       卡片、詳情、篩選與地圖元件
  lib/              API 包裝與型別
```

前端首頁呼叫 `POST /api/search`（關鍵字／地區／房型／月租／捷運距離），以「載入更多」
分頁；詳情由卡片展開。`/search` 使用 `/api/search/map`；固定選項來自 `GET /api/meta`。
房東頁面使用 `/api/landlord/*`，會員頁面（`/login`、`/register`、`/forgot-password`、
`/reset-password`）已接上後端 `/api/*`，頁首以 `GET /api/me` 顯示登入狀態。

## 資料來源

591 房源與搜尋結果直接唯讀 `lateterm`／`app`，由 `scripts/sync_source_data.py` 從
來源 DB 同步（見〈搜尋資料同步〉一節）；同一支腳本在 DB 載入後會把來源
SeaweedFS 的房源圖片增量複製到本機（`sync_images`，預設開）。

`wow.house` 系列原本另有一條 ETL（`scripts/etl_lateterm_to_wow.sql`），已於
2026-11-03 移除；`wow.house` 目前只剩房東房源在使用，`house_kind` 與 `mrt_station`
保留為參考資料。

## 591 同步與地理編碼（`scripts/sync_591.py`）

從 take4 帶入的 591 同步腳本，**591 資料寫入 `lateterm`**；房東房源只補 `wow.house`
的座標與交通（其他 `wow_site` 腳本只讀）：

```bash
cd wow_site
uv run python -m scripts.sync_591 all # 跑完全部爬蟲
uv run python scripts/sync_591.py geocode --dry-run   # 只列出待補座標筆數
uv run python scripts/sync_591.py geocode             # 地址找不到時退回巷弄／路段查詢
```

- 列表掃描涵蓋**台北市與新北市**（591 `region` 1、3），房屋類型與其他步驟不變。
- 地址查詢依序為：完整地址 → 去掉門牌 → 去掉巷弄 → 行政區＋路段（需在該地址所屬縣市內才算命中；
  只處理雙北，基隆與桃園地址不定位）。`geocode` 同時補 `wow.house` 裡還沒有座標的房東房源。
- `NOMINATIM_URL` 預設 `http://localhost:8082`（`scripts/nominatim.yml` 把容器 8080 對外開在
  8082）；`geocode` 會用該 compose 啟動／停止服務。
- `geocode`（非 `--dry-run`）一定會嘗試 `docker compose up`，所以需要保留
  `scripts/nominatim.yml` 且 Docker 可用；沒有 yml 或 Docker 叫不動會直接中止。想改用既有
  Nominatim（`NOMINATIM_URL=http://<tailscale-ip>:8082`）目前仍會被這一步擋住，只能先跑
  `--dry-run`，或自行移除腳本裡的 Docker 管理。
- `scan` / `import-new` / `verify` / `images` 會連 591 與 SeaweedFS，設定同 S3 段落。
- `all` 會先從 TDX 匯入新北市公車站牌（`TDX_CLIENTID`／`TDX_SECRET`，每 7 天一次），
  再重算交通距離；沒設金鑰就跳過。手動執行：
  `uv run python scripts/import_bus_stops.py`（`--force` 重抓、`--dry-run` 只看筆數）。
- `all` 另外會重算交通距離（numpy 已在 base 依賴），591 寫 `app.listing_transit`，
  房東房源寫 `wow.house_stop` 與 `wow.house_feature` 的最近捷運／公車。
- `all` 會跑 591 家具推論（`scripts/infer.py --all`，寫 `app.image_detections` /
  `app.listing_inference`）；圖片要先由 `images` 步驟傳上 SeaweedFS。房東照片的家具
  偵測仍由房東流程處理，不在這一步。
- `all` 最後會推估新房源的裝潢等級（見下一節）；沒裝 `vlm` 套件組或沒放分類器時
  只印出原因並跳過，其他步驟不受影響。
- 房東照片的裝潢／乾濕分離在上傳當下排入分析；失敗或沒跑完的由
  `scripts/analyze_landlord.py` 補跑，`all` 會自動呼叫（`--dry-run` 可先看清單）。

## 裝潢等級（照片推估）

搜尋頁的「裝潢等級」篩選（簡易／中等／高階）來自 `wow.listing_renovation`：每間房源
平均挑 6 張照片，以 SigLIP 2 Base 與 DINOv2 Large 轉成向量，再用邏輯迴歸分類。
三個等級的機率都會存下來，勾選等級時依「所選等級的機率」排序。

| 腳本 | 用途 |
|---|---|
| `scripts/label_renovation.py` | 本機標註網頁（http://127.0.0.1:8765），結果在 `output/renovation_labels/` |
| `scripts/train_renovation.py` | 5 折交叉驗證比較向量模型，產出分類器 `.joblib` |
| `scripts/classify_renovation.py` | 批次推估並寫入資料表；`sync_591.py all` 會自動呼叫 |

部署（伺服器第一次設定）：

```bash
cd wow_site
uv sync --extra vlm                 # Linux 會裝 CPU 版 torch
uv run alembic upgrade head
# 分類器不在版控內，從 SeaweedFS 下載（含裝潢等級與乾濕分離兩個 .joblib）
uv run python -m scripts.fetch_models
uv run python scripts/classify_renovation.py --limit 20 --dry-run
uv run python scripts/classify_bathroom.py --limit 20 --dry-run
```

- 第一次執行會從 Hugging Face 下載 SigLIP 2 Base 與 DINOv2 Large（約 2.7 GB）。
- 只推估「沒推估過、分類器換了、或照片換了」的房源；舊資料只缺照片指紋時只補指紋。
- CPU 上一間約需數秒；全量（約 1.2 萬間）建議在有 GPU 的機器跑完後匯入資料表，
  伺服器只處理每天新增的房源。
- 分類器不進版控，統一由 SeaweedFS 的 `wow-models` 提供（`scripts/fetch_models.py`）；
  GitHub Release
  [`models-2026-11-01`](https://github.com/HSUN0724/houseisgood/releases/tag/models-2026-11-01)
  保留為舊版備份。檔名需維持不變（或用 `RENOVATION_MODEL_PATH`、`BATHROOM_MODEL_PATH` 指定）。
  重新訓練後請更新 `backend/persistence/storage/models.py` 的 `ARTIFACTS` 與上面的下載指令。

### 浴室乾濕分離

「你希望房子有哪些設備」裡的「乾濕分離」也是照片推估，但逐張判斷浴室照片（浴室特徵
只在一張照片上，平均會被稀釋）。候選照片取自 YOLO 偵測到馬桶或浴缸的照片，結果寫進
`wow.listing_photo_feature`，格式與 `app.image_detections` 相同；repository 把兩者
UNION ALL 合併，所以乾濕分離沿用家具的篩選、證據、排名與 AI 助手的租金比較。

| 腳本 | 用途 |
|---|---|
| `scripts/label_bathroom.py` | 逐張標註浴室照片（http://127.0.0.1:8766），結果在 `output/bathroom_labels/` |
| `scripts/train_bathroom.py` | 5 折交叉驗證，產出分類器 `.joblib` |
| `scripts/classify_bathroom.py` | 批次推估並寫入資料表；`sync_591.py all` 會自動呼叫 |

- 分類器放在 `data/models/bathroom-dry-wet.joblib`，與裝潢等級一起由
  `scripts/fetch_models.py` 從 SeaweedFS 下載。
- 只有判為硬體隔間且機率 ≥ 0.6 的照片才算乾濕分離（交叉驗證精確率約 98%、召回率約 84%）；
  浴簾樣本太少，目前不另外分類。
- **部署順序**：先 `alembic upgrade head` 再更新程式。合併查詢會讀 `wow.listing_photo_feature`，
  表不存在時搜尋會出錯。

### AI 助手的「靠近某地標」

助手會把「靠近麥當勞」「附近有便利商店」轉成距離條件；可同時指定多個地標，
例如「附近有消防局還有麥當勞」，預設全部都要符合，租客說「或」時改成任一符合。
點位來自自架 Nominatim 的台灣 OSM 圖資，不需要 Google Places。

| 項目 | 說明 |
|---|---|
| `wow.place` | 雙北生活圈的 POI（名稱、品牌、中文類別別名、經緯度） |
| `scripts/import_places.py` | 從 Nominatim 容器匯出並整表替換；也可單獨執行 |
| `sync_591.py all` | geocode 結束前自動刷新；失敗只印警告，不影響同步 |

- 距離是直線距離。591 有一半的地址只到路段／巷弄，這種房源會標成「約」。
- 卡片會列出每個符合地標的距離；舊的單一地標欄位仍保留給既有前端。
- `YouBike`、`Ubike`、`微笑單車` 也可當作 `near_places`／`nearby_places` 的
  關鍵字；只取站點位置，不含可借／可還數量。資料來源與 `GET /api/youbike`
  相同，兩市都不需要金鑰。
- 要更新 POI 得先換掉 Nominatim 的 PBF，否則只是重寫同一批資料。

租客問「這間房源附近有麥當勞和便利商店嗎」或「大安區附近有麥當勞嗎」時，
助手使用 `nearby_places`，一次可比對多個關鍵字。房源模式用直線距離；行政區
模式依 `wow.district_boundary` 的 OSM 邊界判定，邊界由
`scripts/import_district_boundaries.py` 從 Nominatim 匯入（換 PBF 或行政區
調整後重跑）：

```bash
uv run python scripts/import_district_boundaries.py
```

## 圖片物件儲存（SeaweedFS）

圖片的二進位檔存在 SeaweedFS，資料庫只存物件 key（`wow.house_image.storage_key`）；
key 規則與設計見 [`../docs/design/storage.md`](../docs/design/storage.md)。網站上的
房源圖片（列表封面、詳情圖片）即由此提供。

### 回填 `storage_key`

```bash
cd wow_site
uv run python scripts/backfill_storage_key.py --dry-run   # 只統計，不寫入
uv run python scripts/backfill_storage_key.py             # 寫入
```

- 依 `wow.house` 的 `source` / `source_listing_id` 與 `house_image.sort_order` 推算 key
  （`591/<source_listing_id>/<source_listing_id>_<NNN>.jpg`）。
- **只寫入 bucket 內確實存在的物件**，因此可重複執行；爬蟲新抓、尚未上傳的圖片不會
  拿到指向不存在物件的 key。
- 連線資訊來自 `DATABASE_URL` 與 `S3_*`（未設定 `S3_BUCKET` 時為 `rental-images`）。
- **讀取**：房東房源詳情以 `storage_key` 產生圖片網址——有值時回傳
  `<S3_PUBLIC_URL>/<bucket>/<key>`（未設定 `S3_PUBLIC_URL` 時沿用 `S3_ENDPOINT`），
  為空時才退回原始來源網址。591 房源的圖片則直接由 `lateterm.listing` 的 id 與位置
  推導（不經 `house_image`）。**瀏覽器直接向 SeaweedFS 取圖，後端不代理**，因此
  `S3_PUBLIC_URL` 必須是瀏覽器連得到的位址（本機預設 `http://localhost:8333`）。
- 縮圖物件尚未產生，因此已轉存的圖片 `thumbnail_url` 與 `url` 相同（尺寸為原圖）。
- `POST /api/detection/analyze` 仍從 591 下載圖片，尚未改走物件儲存。

## 相關文件

- [`docs/api/wow-site-api.md`](../docs/api/wow-site-api.md)：後端 API 文件
- [`docs/db/wow-site-db.md`](../docs/db/wow-site-db.md)：資料庫結構文件
- [`docs/design/storage.md`](../docs/design/storage.md)：圖片物件儲存（SeaweedFS）設計
- [`docs/design/login.md`](../docs/design/login.md)：登入介面（前後端皆已實作並串接）
- [`docs/design/auth.md`](../docs/design/auth.md)：會員資料模型與會話管理
- [`docs/ops/deployment.md`](../docs/ops/deployment.md)：正式站維運手冊（部署、重啟、驗證、故障排除）
- [`docs/README.md`](../docs/README.md)：文件總索引
