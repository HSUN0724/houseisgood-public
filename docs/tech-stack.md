# WOW 挖屋 技術總覽

整理日期：2026-11-10

WOW 挖屋是租屋搜尋網站：前端 Next.js、後端 FastAPI、資料庫 PostgreSQL（含 PostGIS），照片存在 SeaweedFS，並以 YOLO 與 SigLIP2／DINOv2 分類器分析房源照片、以 Google Gemini 提供 AI 租屋助手。正式站跑在一台 Ubuntu 主機上，由 systemd 管理三個服務。

| 層 | 主要技術 |
| --- | --- |
| 前端 | Next.js 16、React 19、TypeScript 5、Tailwind CSS 3.4、Google Maps JavaScript API |
| 後端 | Python、FastAPI、Uvicorn、SQLAlchemy 2、Pydantic v2、Alembic、uv |
| 資料庫 | PostgreSQL 18、PostGIS、pg_trgm |
| 物件儲存 | SeaweedFS（S3 相容，boto3） |
| AI／模型 | YOLO26m（Ultralytics）、SigLIP2 Base + DINOv2 Large + 邏輯迴歸、OpenNSFW2、Google Gemini |
| 外部資料 | 591 租屋網、TDX 運輸資料、YouBike 即時資料、自架 Nominatim（OpenStreetMap） |
| 部署 | Ubuntu 26.04、systemd、nginx、Tailscale、Node 24 |

本文只涵蓋正式網站 `wow_site/`。根目錄的 `app/`、`web/`、`demo_site/` 是第一版「租得準」時期的舊程式，見[最後一節](#八舊版程式)。

## 一、系統架構

```mermaid
flowchart LR
    user([使用者瀏覽器])
    admin([管理員])

    subgraph host[正式主機 Ubuntu 26.04]
        nginx[nginx<br/>內網入口]
        fe[wow-frontend<br/>Next.js :3000]
        be[wow-backend<br/>FastAPI / Uvicorn :8000]
        worker[wow-worker<br/>背景任務]
        pg[(PostgreSQL 18<br/>PostGIS / pg_trgm)]
        nsfw[NSFW 常駐程序<br/>TensorFlow]
        vlm[VLM 子程序<br/>SigLIP2 + DINOv2]
    end

    s3[(SeaweedFS<br/>rental-images / wow-models)]
    gemini[Google Gemini API]
    maps[Google Maps JS API]
    nomi[自架 Nominatim<br/>OpenStreetMap]
    ext[591 / TDX / YouBike]

    user --> nginx --> fe
    admin --> nginx
    user -. 地圖 .-> maps
    fe -- "/api/* rewrites" --> be
    be --> pg
    be --> s3
    be --> gemini
    be --> nomi
    be --> nsfw
    be --> vlm
    worker --> pg
    worker --> ext
    worker --> s3
```

- 前端只處理畫面；`/api/*` 由 Next.js rewrites 轉給 FastAPI，瀏覽器不直接連後端。
- 較重的模型（NSFW、VLM）在獨立的 Python 程序執行，避免 TensorFlow／PyTorch 拖慢網站主程序。
- 外網連線不經過本機 nginx，直接打應用埠（細節見 [正式站維運手冊](./ops/deployment.md)）。

## 二、前端

| 類別 | 技術 | 用途 |
| --- | --- | --- |
| 框架 | **Next.js 16**（App Router）＋ **React 19** | 頁面、路由、伺服器端渲染 |
| 語言 | **TypeScript 5** | 型別檢查（`npm run typecheck`） |
| 樣式 | **Tailwind CSS 3.4**、PostCSS、Autoprefixer | 版面、手機版、深色模式 |
| 地圖 | **Google Maps JS API**（`@googlemaps/js-api-loader`）、`@googlemaps/markerclusterer` | 地圖找房、房源聚合點 |
| 拖拉 | **dnd-kit**（core／sortable／modifiers） | 後台排序 |
| Markdown | **react-markdown** | 顯示 AI 助手回覆 |
| 測試 | **Vitest 5**、Testing Library、jsdom、Node 內建 test | 元件與工具函式測試 |

主要頁面：首頁、搜尋（列表／地圖）、房源詳情、比較、收藏、AI 租屋助手、房東專區、會員（登入／註冊／忘記密碼）、管理後台。

## 三、後端

| 類別 | 技術 | 用途 |
| --- | --- | --- |
| 語言／套件 | **Python**（≥ 3.11）、**uv** | `pyproject.toml` 依用途分組：`detection`、`detection-yolo`、`vlm`、`dev` |
| Web 框架 | **FastAPI**、**Uvicorn** | REST API；AI 助手用 SSE 串流回覆 |
| 資料驗證 | **Pydantic v2**、pydantic-settings | 請求／回應結構、`.env` 設定 |
| ORM | **SQLAlchemy 2**、**psycopg 3** | 資料存取 |
| 資料表版本 | **Alembic** | 40 個 migration，管理 `wow`／`lateterm`／`app`／`rentdezhun` |
| 日誌 | **structlog** | console 或 JSON 格式 |
| 會員安全 | **Argon2**、Session cookie、CSRF、登入次數限制與鎖定 | 會員與管理員登入 |
| 寄信 | **SMTP**（STARTTLS） | Email 驗證碼、重設密碼 |
| 物件儲存 | **boto3** → SeaweedFS | 房源照片、推廣圖片、模型檔 |
| 資料抓取 | **requests**、**BeautifulSoup**、**lxml** | 591 同步 |
| 其他 | httpx、numpy、Pillow、PyYAML、python-multipart | 外部 API、交通距離計算、圖片驗證、上傳表單 |
| 測試 | **pytest**、aiosmtpd、openpyxl | 單元／整合測試、假寄信伺服器、匯出報表 |

### 分層與一次請求的流程

```mermaid
sequenceDiagram
    participant B as 瀏覽器
    participant N as Next.js
    participant R as routers/
    participant D as deps.py
    participant S as services/
    participant P as repositories/
    participant DB as PostgreSQL

    B->>N: 頁面操作
    N->>R: /api/... (rewrites)
    R->>D: Depends(get_xxx_service)
    D-->>R: Service(Repository, UnitOfWork)
    R->>S: 呼叫商業邏輯
    Note over S: @Transactional 交易邊界
    S->>P: 資料存取
    P->>DB: SQL (SQLAlchemy)
    DB-->>P: 資料列
    P-->>S: ORM 物件
    S-->>R: 結果
    R-->>N: JSON（Pydantic schema）
    N-->>B: 畫面更新
```

| 層 | 資料夾 | 責任 |
| --- | --- | --- |
| HTTP 介面 | `routers/` | 請求與回應，不寫商業邏輯 |
| 依賴組裝 | `deps.py` | 每個請求建立一個 Session，注入 repository／service |
| 商業邏輯 | `services/` | 交易邊界（`@Transactional`、UnitOfWork） |
| 資料存取 | `repositories/` | 接收顯式傳入的 Session |
| 資料模型 | `models/`、`schemas/` | ORM 模型、HTTP 契約 |
| 基礎設施 | `persistence/` | 資料庫、SeaweedFS、SMTP |

### AI 租屋助手

```mermaid
flowchart LR
    q[使用者提問] --> api[assistant router<br/>SSE 串流]
    api --> svc[assistant_service]
    svc --> g[Gemini<br/>function calling]
    g -- 呼叫工具 --> tools
    subgraph tools[可用工具]
        t1[search_listings<br/>搜尋房源]
        t2[relax_search<br/>放寬條件]
        t3[compare_listings<br/>比較房源]
        t4[rent_median<br/>租金中位數]
        t5[listing_facilities<br/>房源設備]
        t6[nearby_nimby<br/>嫌惡設施]
        t7[nearby_places<br/>周邊地點]
    end
    tools --> db[(PostgreSQL)]
    tools -- 結果 --> g
    g --> ans[回覆<br/>react-markdown 顯示]
```

- 模型：`gemini-3.5-flash-lite`；有使用次數限制（預設每小時 20 次）。
- 對話存在 `conversation`、`conversation_message`。

## 四、資料庫

| 項目 | 內容 |
| --- | --- |
| 資料庫 | **PostgreSQL 18**（正式機同機）；本機開發用 Docker Compose（附 Adminer） |
| 擴充 | **PostGIS**（安裝在 `lateterm` schema，捷運站等地理座標使用）、**pg_trgm**（`wow` schema，模糊搜尋） |
| 搜尋 | 中文二字詞索引 `listing_bigram` ＋ pg_trgm |
| 備份 | 後台批次任務執行 `scripts/backup_database.py` |

```mermaid
flowchart TB
    subgraph wow[schema: wow（主要）]
        direction LR
        listing[房源<br/>house · house_image · house_feature<br/>house_facility · house_text]
        member[會員<br/>users · sessions · favorite<br/>email_verifications · password_reset_tokens]
        chat[AI 助手<br/>conversation · conversation_message]
        vision[影像分析<br/>image_detection · detection_run · listing_detection<br/>listing_renovation · listing_photo_feature]
        landlord[房東<br/>landlord_listing]
        backoffice[後台<br/>admin_users · admin_sessions · admin_audit_log<br/>admin_job* · promo_slide]
        geo[周邊與搜尋<br/>place · nimby · mrt_station · district_boundary<br/>listing_bigram]
    end
    subgraph lateterm[schema: lateterm（爬蟲專案擁有，唯讀）]
        src[591 原始刊登<br/>listing · source_listings · ml_listing_features]
    end
    subgraph app[schema: app（批次結果，唯讀）]
        det591[591 推論與交通<br/>image_detections · listing_inference · listing_transit]
    end
    src --> listing
    listing --- vision
    listing --- geo
    src --- det591
```

完整欄位見 [資料庫結構](./db/wow-site-db.md)。

## 五、AI 與模型

### 上線中的模型

| 用途 | 模型 | 技術 | 執行位置 |
| --- | --- | --- | --- |
| 家具／設備偵測（18 類） | **YOLO26m**（`yolo26m_best.pt`） | Ultralytics | 591 批次推論、房東背景分析 |
| 裝潢等級（簡易／中等／高階） | **SigLIP2 Base + DINOv2 Large** 向量 → 邏輯迴歸 | transformers、PyTorch、scikit-learn | VLM 子程序、批次 |
| 浴室乾濕分離 | 同上（逐張照片） | 同上 | 同上 |
| 房東照片安全審核 | **OpenNSFW2** | TensorFlow／Keras（獨立 Python 3.11） | 常駐程序（Unix socket） |
| AI 租屋助手 | **Google Gemini** `gemini-3.5-flash-lite` | REST API、function calling | 外部服務 |
| 需求比對與推薦 | 規則式比對 ＋ 計分 | 純 Python（`backend/recommendation/`） | 後端 |

偵測模組另保留可切換的後端：YOLO-World、SigLIP2 與 Laya Vision（判斷是否有窗；Laya 權重為非商用授權）。

### 591 照片怎麼變成網站上的資訊

```mermaid
flowchart LR
    img[房源照片<br/>SeaweedFS] --> yolo[YOLO26m<br/>家具偵測]
    img --> emb[SigLIP2 + DINOv2<br/>照片向量]
    yolo --> fac[偵測結果<br/>591：app.image_detections<br/>網站房源：house_facility]
    yolo -- 馬桶／浴缸候選 --> bath
    emb --> reno[裝潢等級分類器]
    emb --> bath[乾濕分離分類器]
    reno --> r1[listing_renovation]
    bath --> r2[listing_photo_feature]
    fac & r1 & r2 --> ui[搜尋篩選<br/>房源詳情<br/>AI 助手]
```

### 模型從訓練到上線

```mermaid
flowchart LR
    a[591 照片] --> b[人工標註<br/>Label Studio／自製標註工具]
    b --> c[資料集<br/>以物件分組切分]
    c --> d[訓練<br/>Ultralytics／scikit-learn<br/>RTX 5050 · CUDA 12.8]
    d --> e[評估<br/>5 折 CV／test 集]
    e --> f{勝出?}
    f -- 否 --> b
    f -- 是 --> g[上傳 SeaweedFS<br/>wow-models/名稱/sha256]
    g --> h[fetch_models.py<br/>下載並核對 sha256]
    h --> i[正式站推論]
```

| 步驟 | 工具／程式 | 產出 |
| --- | --- | --- |
| 標註 | Label Studio（YOLO）；`label_renovation.py`、`label_bathroom.py`（分類器） | 標註檔 |
| 建資料集 | `prepare_yolo_dataset.py` | train／val／test |
| 訓練 | `train_yolo.ps1`；`train_renovation.py`、`train_bathroom.py` | `best.pt`、`.joblib` |
| 評估 | Ultralytics val；5 折交叉驗證 | mAP、準確率、混淆矩陣 |
| 發布 | 上傳 SeaweedFS `wow-models`，在 `backend/persistence/storage/models.py` 登記 sha256 | 內容定址的模型檔 |
| 部署 | `scripts/fetch_models.py` | `data/models/` |

各模型的比較數據見 [`docs/ml/`](./ml/)：[照片分類器](./ml/classifier-evaluation.md)、[YOLO](./ml/yolo-evaluation.md)、[YOLO 訓練說明](./ml/yolo-training.md)、[OpenCLIP（已移除）](./ml/openclip-evaluation.md)。

## 六、資料流程

### 591 定期同步（`scripts/sync_591.py all`）

```mermaid
flowchart TB
    s1[scan<br/>掃 591 列表頁] --> s2[import-new<br/>匯入新刊登]
    s2 --> s3[verify<br/>連續 2 次 404 才下架]
    s3 --> s4[images<br/>下載照片 → SeaweedFS]
    s4 --> s5[geocode<br/>Nominatim 補座標]
    s5 --> s6[infer<br/>YOLO 家具偵測]
    s6 --> s7[照片分類<br/>裝潢等級、乾濕分離]
    s7 --> s8[房東房源分析]
    s8 --> s9[公車站同步<br/>TDX]
    s9 --> s10[重算交通距離<br/>捷運／公車／YouBike]
```

| 步驟 | 做什麼 | 使用的技術 |
| --- | --- | --- |
| scan | 掃 4 種房屋類型的列表頁 | requests、BeautifulSoup、lxml |
| import-new | 匯入資料庫沒有的刊登 | SQLAlchemy |
| verify | 列表沒出現的刊登打詳情頁確認，連續 2 次 404 才下架 | requests |
| images | 下載 591 照片並上傳 | boto3 → SeaweedFS |
| geocode | 地址轉座標（自動啟動、跑完關閉 Nominatim 容器） | 自架 Nominatim、Docker |
| infer | 家具偵測，結果寫入 `app.image_detections`／`app.listing_inference` | Ultralytics YOLO26m |
| 照片分類 | 裝潢等級、浴室乾濕分離 | SigLIP2、DINOv2、scikit-learn |
| 公車站 | 新北公車站牌（7 天內同步過就跳過） | TDX API |
| 交通距離 | 重算每間房源到捷運、公車、YouBike 的距離 | numpy、PostGIS |

同步由後台的背景任務排程執行（預設每 60 分鐘），也可手動執行。

### 房東自刊照片

```mermaid
flowchart LR
    up[房東上傳照片] --> v[內容驗證<br/>Pillow]
    v --> n[安全審核<br/>OpenNSFW2]
    n -- 不通過 --> x[拒絕並清理]
    n -- 通過 --> st[存到 SeaweedFS]
    st --> y[YOLO26m 家具辨識]
    st --> r[裝潢等級<br/>6 張平均取樣]
    y -- 馬桶／浴缸候選 --> b[浴室乾濕分離]
    y & r & b --> ea[environment_analysis<br/>房東確認設備]
```

家具辨識與裝潢等級同時進行，互不影響；浴室要等家具辨識找出浴室候選照片後才執行。細節見 [房東自刊](./design/landlord.md)。

## 七、部署與維運

```mermaid
flowchart LR
    subgraph net[網路]
        lan[內網 wow.idv.tw]
        wan[外網]
        ts[Tailscale<br/>遠端管理]
    end
    subgraph host[Ubuntu 26.04 · systemd]
        nginx[nginx :443]
        fe[wow-frontend<br/>Node 24 · next start :3000]
        be[wow-backend<br/>uvicorn :8000]
        wk[wow-worker<br/>admin_job_worker]
        pg[(PostgreSQL 18)]
    end
    s3[(SeaweedFS)]
    lan --> nginx --> fe & be
    wan --> fe & be
    ts -.-> host
    fe --> be
    be --> pg & s3
    wk --> pg & s3
```

| 項目 | 內容 |
| --- | --- |
| 主機 | Ubuntu 26.04 LTS，systemd 259 |
| 服務 | `wow-backend`、`wow-frontend`、`wow-worker`（unit 檔在 `wow_site/deploy/systemd/`，有進版控） |
| 入口 | 內網經 nginx；外網直接連應用埠 |
| 遠端 | Tailscale |
| 模型 | SeaweedFS `wow-models`（不對外），`fetch_models.py` 下載 |
| 本機開發 | Docker Compose：PostgreSQL、Adminer、SeaweedFS |
| 版本控制 | Git、GitHub（PR 流程） |

操作步驟見 [正式站維運手冊](./ops/deployment.md)、[systemd 服務設定](../wow_site/deploy/systemd/README.md)。

## 八、舊版程式

| 資料夾 | 內容 |
| --- | --- |
| `app/` | 第一版 FastAPI（租得準） |
| `web/` | 第一版 Next.js 前端 |
| `demo_site/` | 展示用網站 |
| `591_webcrawler/` | 591 爬蟲（requests、BeautifulSoup） |

正式網站的功能都已整合進 `wow_site/`。
