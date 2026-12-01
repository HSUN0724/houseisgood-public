# 租得準｜租房需求者版六人技術執行設計

版本：v1.0  
日期：2026-09-17  
展示期限：2026-11-19  
文件狀態：已確認方案 B、六人執行＋第七位 PM、Supabase Auth 電子郵件登入；供團隊確認後進入實作計畫  

## 1. 文件目的與依據

本文件將以下四份文件整理為可執行的六人開發方式：

- 《租得準｜房客版 PRD v0.4：刊登租金比較版》
- 《租得準｜房客版 SRS v0.1：依 PRD v0.4》
- 《租得準｜房客版 SAD v0.2：刊登租金比較版》
- 《2026-09-16-rent-right-design.md》

本文件補入目前已確認的新條件：

1. 專案共有七人；第七位負責 PM、需求決策與整合管理，另外六位負責開發。
2. 2026-11-19 必須完成展示。
3. 團隊已取得 591 房源欄位、刊登文字與照片；YOLO 尚未開始處理。
4. 採用「模組主責＋每週垂直切片」的方案 B。
5. 加入 Supabase Auth 電子郵件登入。
6. 登入後保存個人資料、收藏房源、搜尋條件、比較清單、瀏覽紀錄與推薦紀錄。

本文件是設計與執行流程，不宣稱模型已訓練、資料已完成標註或驗收已通過。

## 2. 產品定位：使用者是租房需求者

### 2.1 唯一主要使用者

本產品的主要使用者是正在尋找居住房源的**租房需求者**，例如學生、小家庭與單身族。

租房需求者會：

- 註冊及登入。
- 設定必要條件與偏好。
- 取得既有 591 房源的推薦結果。
- 查看房源品質或個人匹配等級。
- 查看刊登文字、照片與模型證據。
- 比較相似房源的刊登租金與中位數。
- 收藏房源、保存搜尋、建立比較清單。
- 查看自己的瀏覽與推薦紀錄。
- 選出值得優先實際看房的房源。

### 2.2 明確排除

第一版不包含：

- 房東刊登或管理房源。
- 房東上傳房屋照片。
- 房東租金定價建議。
- CatBoost 租金預測、預測區間或 MAE／MAPE 驗收。
- 房屋改善後自動調價或房東改善建議。
- 內建預約、成交、付款、會員等級或房東角色。
- 原生手機應用程式。

### 2.3 核心使用者流程

```mermaid
flowchart LR
    U[租房需求者] --> A[註冊或登入]
    A --> Q[設定必要條件與偏好]
    Q --> F[篩選既有591房源]
    F --> E[讀取文字與圖片分析證據]
    E --> S[計分、分級與推薦排序]
    S --> X[顯示推薦原因與不確定項目]
    X --> R[比較相似房源刊登租金]
    R --> P[結果頁再篩租金]
    P --> C[收藏、保存搜尋或加入比較]
    C --> V[選出優先看房物件]
```

## 3. 四份文件的共同結論與落差

### 3.1 已一致的部分

- 網頁優先，前端採 Next.js＋TypeScript。
- 後端採 Python＋FastAPI＋Pydantic。
- 圖片辨識保留 YOLO、EfficientNet-B0 與 VLM 的不同責任。
- 相似物件中位數是刊登租金比較，不是預測價或成交價。
- 租金不納入房源品質分或個人匹配分。
- 有偏好時顯示個人匹配；無偏好時顯示房源品質。
- 圖片分析、分數與原因必須可追溯。
- 從送出需求到全部推薦與分析顯示完成須不超過 60 秒。
- 五名租房需求者中至少四名能選出至少一間優先看房物件，且至少四名認為推薦原因有幫助。

### 3.2 需要本文件修正的部分

| 文件原背景 | 本次正式處理 |
|---|---|
| 七人協作但責任未分 | 第七位 PM；六位執行者固定主責 |
| 舊 MVP 是房東上傳與租金估價 | 只保留技術骨架，重做租房需求者流程與契約 |
| 登入、會員與紀錄未定義 | 加入單一租房需求者帳戶與個人資料功能 |
| D-01～D-12 尚未完成 | 建立決策時限、責任人與阻塞規則 |
| 資料與模型可能查詢時即時計算 | 591 圖片與文字優先離線分析，線上查詢只組裝結果 |

## 4. 執行策略選擇

採用方案 B：**模組主責＋垂直切片**。

六人各自擁有主要技術模組，但每週必須共同交付一條可由租房需求者操作的完整路徑。不得以「我的模組已完成」取代端到端驗收。

展示 Adapter 可用於前端開發及服務降級，但畫面、API 與測試必須明確標示 `demo`、`manual_gold` 或 `model`，不得將展示輸出當成正式模型驗收結果。

## 5. 技術架構

### 5.1 第一版技術選型

| 領域 | 技術 | 決策 |
|---|---|---|
| 前端 | Next.js 16、React 19、TypeScript | 沿用既有骨架，重做租房需求者介面 |
| 身分驗證 | Supabase Auth 電子郵件登入 | 託管註冊、登入、Session與密碼流程 |
| 後端 | Python 3.11、FastAPI、Pydantic | API、資料驗證、推薦協調與計分 |
| 資料庫 | PostgreSQL、SQLAlchemy、Alembic | 房源、證據、個人資料與版本紀錄 |
| 權限 | Supabase RLS＋FastAPI物件權限檢查 | 使用者只能讀寫自己的資料 |
| 資料處理 | pandas | 591匯入、清理、標準化與去重 |
| 圖片處理 | Pillow、OpenCV | 格式、品質與可用性處理 |
| 定位模型 | Ultralytics YOLO Detection | 需要框與位置證據的特徵 |
| 分類模型 | PyTorch＋EfficientNet-B0 | 空間分類與照片級多標籤 |
| VLM | 固定結構輸出的 VLM Adapter | 裝潢四子項及補充說明 |
| 模型評估 | scikit-learn及模型原生指標 | Precision、Recall、F1、mAP與混淆矩陣 |
| 測試 | pytest、Vitest、Playwright | 規則、API、前端、安全與端到端 |
| 開發環境 | Docker Compose 可選 | 統一 PostgreSQL 與服務啟動；不作第一週阻塞 |
| 第一版不使用 | CatBoost、必要微服務拆分、必要 Celery | 不預測租金；先以可重跑批次分析 |

### 5.2 系統責任圖

```mermaid
flowchart TB
    U[租房需求者瀏覽器] --> W[Next.js租房需求介面]
    W --> AUTH[Supabase Auth]
    AUTH --> SESSION[安全Session]
    W --> API[FastAPI]
    SESSION --> API

    API --> ORCH[推薦流程協調]
    ORCH --> FILTER[必要條件篩選]
    ORCH --> SCORE[品質／個人匹配計分]
    ORCH --> RENT[刊登租金比較]
    ORCH --> EXPLAIN[推薦原因]
    ORCH --> USERDATA[收藏／搜尋／比較／歷史]

    FILTER --> DB[(PostgreSQL)]
    SCORE --> DB
    RENT --> DB
    USERDATA --> DB

    RAW[591房源、文字、照片] --> PIPE[離線資料管線]
    PIPE --> DB
    PIPE --> Y[YOLO Adapter]
    PIPE --> C[EfficientNet Adapter]
    PIPE --> V[VLM Adapter]
    Y --> EV[共同證據格式]
    C --> EV
    V --> EV
    EV --> DB
```

### 5.3 核心不變條件

1. 租金比較不得成為評分輸入。
2. VLM不得覆蓋核心分類結果。
3. YOLO、分類與VLM不得對同一特徵重複加分。
4. 模型或服務失敗不得轉成「設備不存在」。
5. 前端只呈現後端分數，不自行重算計分公式。
6. 每個原因可回查刊登、照片、模型版本與規則版本。
7. 使用者個人資料與房源固定分析分離。
8. 任何 `/me/*` 資源均須在伺服器端檢查身分與所有權。
9. 個人化結果不得進入共用快取。
10. 591 圖片與文字優先離線分析；線上查詢不得重新跑全部模型。

## 6. 建議專案結構

```text
rent-right/
├─ apps/
│  ├─ web/                    # 租房需求者介面、登入與個人中心
│  └─ api/                    # FastAPI、推薦、計分、權限與查詢
├─ pipelines/
│  ├─ ingest/                 # 591原始資料匯入
│  ├─ normalize/              # 欄位標準化
│  ├─ deduplicate/            # 刊登及圖片去重
│  └─ analyze/                # 離線文字與圖片分析
├─ ml/
│  ├─ yolo/                   # 框選標註、訓練與評估
│  ├─ classifier/             # 空間／多標籤分類
│  └─ vlm/                    # Prompt、結構輸出與評估
├─ contracts/                 # API範例、狀態與欄位說明
├─ migrations/                # Alembic資料庫版本
├─ tests/
│  ├─ fixtures/               # 固定房源、證據及帳戶
│  ├─ security/               # Auth、所有權、CSRF、限流
│  └─ e2e/                    # 租房需求者完整流程
├─ docs/
│  ├─ decisions/              # D-01～D-12決策紀錄
│  ├─ annotation/             # YOLO／分類／VLM標註手冊
│  └─ runbooks/               # 匯入、訓練、啟動與展示
└─ compose.yaml
```

## 7. 登入、個人資料與安全設計

### 7.1 帳戶範圍

第一版只有 `renter` 一種產品角色。房東與管理後台不在範圍內；必要的資料維護使用離線程序或受限維運工具，不建立展示用管理者介面。

### 7.2 使用者資料實體

```mermaid
erDiagram
    AUTH_USER ||--|| USER_PROFILE : has
    AUTH_USER ||--o{ FAVORITE : owns
    AUTH_USER ||--o{ SAVED_SEARCH : owns
    AUTH_USER ||--o{ COMPARISON_LIST : owns
    COMPARISON_LIST ||--o{ COMPARISON_ITEM : contains
    AUTH_USER ||--o{ VIEW_EVENT : generates
    AUTH_USER ||--o{ RECOMMENDATION_RUN : requests
    LISTING ||--o{ FAVORITE : referenced
    LISTING ||--o{ COMPARISON_ITEM : referenced
    LISTING ||--o{ VIEW_EVENT : viewed
    SAVED_SEARCH ||--o{ RECOMMENDATION_RUN : may_trigger
```

| 實體 | 最低欄位 |
|---|---|
| `user_profiles` | `user_id`、`display_name`、建立／更新時間 |
| `favorites` | `user_id`、`listing_id`、建立時間；使用者與房源組合唯一 |
| `saved_searches` | UUID、`user_id`、名稱、需求條件JSON、建立／更新時間 |
| `comparison_lists` | UUID、`user_id`、名稱、建立／更新時間 |
| `comparison_items` | 清單ID、房源ID、順序、加入時間 |
| `view_events` | UUID、`user_id`、房源ID、查看時間 |
| `recommendation_runs` | UUID、`user_id`、查詢快照、結果房源ID、規則／模型版本、時間 |

電子郵件與密碼驗證資訊由 Supabase Auth 管理。產品資料表不保存明文密碼、密碼雜湊、Session Token或Refresh Token。

### 7.3 登入與個人功能流程

```mermaid
flowchart TB
    V[訪客] --> L[電子郵件註冊或登入]
    L --> SA[Supabase Auth驗證]
    SA --> S[建立HttpOnly Session]
    S --> HOME[租房需求者首頁]
    HOME --> SEARCH[設定租房需求]
    SEARCH --> REC[取得推薦]
    REC --> ACT{個人操作}
    ACT --> F[收藏]
    ACT --> SS[保存搜尋]
    ACT --> CL[加入比較清單]
    ACT --> VH[記錄瀏覽／推薦]
    F --> OWN[(使用者專屬資料)]
    SS --> OWN
    CL --> OWN
    VH --> OWN
    OWN --> ME[個人中心]
    ME --> DEL[刪除或清除自己的資料]
```

### 7.4 安全要求

- Session識別資訊只放在 `HttpOnly` Cookie，不放進 `localStorage`。
- 正式環境Cookie啟用 `Secure`；本機HTTP開發以環境設定關閉，不能硬編碼。
- `SameSite=Lax` 作基線；所有Cookie驗證的POST／PATCH／DELETE須有CSRF Token與Origin檢查。
- FastAPI以共用Dependency保護私人Router，採預設拒絕；不能散落於各Handler自行判斷。
- RLS限制每位使用者只能操作自己的資料；FastAPI仍須做物件層級所有權檢查。
- 登入、註冊、重設密碼及高成本推薦端點須有IP與使用者層級限流。
- 對外資源ID採隨機UUID，不使用可枚舉流水號。
- Pydantic寫入模型拒絕未定義欄位，避免Mass Assignment。
- API使用明確Response Model，不回傳內部權限或Auth欄位。
- SQLAlchemy查詢必須參數化，禁止字串拼接SQL。
- CORS只允許正式前端來源；不得以萬用來源搭配Credentials。
- 正式環境關閉或保護FastAPI `/docs`、`/redoc`與`/openapi.json`。
- 設定CSP、`nosniff`、Clickjacking、Referrer與Permissions Policy。
- 日誌遮蔽Cookie、Authorization、密碼、Token與完整個人查詢內容。
- 個人化API回應使用 `private/no-store`，不可跨使用者快取。
- 密碼重設與驗證連結只使用設定好的正式Origin，不信任來自Request的Host。
- 使用者可以刪除收藏、搜尋、比較與歷史；保存期限由PM在9/26前簽核。

### 7.5 登入驗收

| 編號 | 驗收行為 |
|---|---|
| AUTH-01 | 可完成電子郵件註冊、登入、登出與Session恢復 |
| AUTH-02 | 未登入存取私人API回傳401 |
| AUTH-03 | 使用者A無法讀寫使用者B的收藏、搜尋、比較或歷史 |
| AUTH-04 | 正式Cookie具HttpOnly、Secure與合適SameSite設定 |
| AUTH-05 | Cookie驗證的狀態變更請求缺CSRF或Origin不符時被拒絕 |
| AUTH-06 | 登入與重設密碼超過限制時回傳429或由平台阻擋 |
| AUTH-07 | 個人化回應不被共享快取，登出後不可繼續使用舊Session |
| AUTH-08 | 使用者能刪除自己的收藏、搜尋、比較清單與歷史 |

## 8. 591資料與模型實際流程

### 8.1 離線資料與模型總流程

```mermaid
flowchart TB
    R[591原始欄位、文字與照片] --> RAW[唯讀Raw版本]
    RAW --> N[欄位清理與標準化]
    N --> D1[來源＋刊登ID去重]
    D1 --> D2[SHA-256相同圖片]
    D2 --> D3[pHash疑似近似圖片]
    D3 --> DB1[(標準房源與照片)]

    DB1 --> SPLIT[以房源為單位切分資料]
    SPLIT --> AY[YOLO框選標註]
    SPLIT --> AC[空間與多標籤標註]
    SPLIT --> AV[VLM裝潢黃金答案]

    AY --> TY[YOLO訓練與評估]
    AC --> TC[EfficientNet訓練與評估]
    AV --> TV[VLM Prompt與評估]

    TY --> APPROVE{是否達核准門檻}
    TC --> APPROVE
    TV --> APPROVE
    APPROVE -->|否| REVIEW[檢查資料、標註與錯誤]
    REVIEW --> AY
    REVIEW --> AC
    REVIEW --> AV
    APPROVE -->|是| REG[核准模型與版本]

    REG --> BATCH[離線批次推論]
    DB1 --> BATCH
    BATCH --> RAW_EV[(原始模型證據)]
    RAW_EV --> MERGE[證據整合]
    MERGE --> FEAT[(房源整合特徵)]
```

### 8.2 資料規則

1. 原始591資料只能新增版本，不直接覆寫。
2. 所有清理程序必須可重跑；不得直接手改正式結果。
3. pHash只標記疑似近似，不直接刪除或合併。
4. 訓練、驗證與測試以房源ID切分，同房源照片不得跨集合。
5. 鎖定測試集後不得因模型表現不佳而搬回訓練集。
6. 標註手冊必須包含正例、反例、不確定與遮擋案例。
7. 每筆證據保留模型版本、照片ID、分析時間與錯誤狀態。

### 8.3 三類模型責任

| 模組 | 負責 | 不負責 |
|---|---|---|
| YOLO | 需要位置框的物件、類別、框、信心與照片 | 總分、租金、沒有框即不存在 |
| EfficientNet | 空間分類、照片級設備多標籤、信心 | 位置框、自由文字原因、最終總分 |
| VLM | 固定裝潢四子項與理由、補充描述 | 覆蓋核心分類、自由產生總分 |

VLM裝潢四項固定為：固定裝潢／系統櫃、牆地面裝修、固定燈具等配件、風格一致或明顯裝修痕跡。每項只允許 `yes`、`no`、`uncertain`，由規則層將 `yes` 換算為1分。

### 8.4 共同證據契約

原始模型輸出必須先轉換成共同格式：

```text
listing_id
photo_id
feature_code
source_type: listing | yolo | classifier | vlm | manual_gold
raw_label
confidence
visibility
bounding_box (optional)
model_name
model_version
analyzed_at
error_code (optional)
```

證據整合後的狀態固定為：

```text
present
not_seen_in_photo
undetermined
not_applicable
service_failed
```

`service_failed`不能被轉成`not_seen_in_photo`或零分房源事實。

## 9. 線上推薦與個人資料流程

```mermaid
sequenceDiagram
    participant U as 租房需求者
    participant W as Next.js
    participant A as Auth
    participant API as FastAPI
    participant DB as PostgreSQL
    participant S as 規則計分
    participant R as 租金比較

    U->>W: 登入
    W->>A: 驗證電子郵件與Session
    A-->>W: 使用者身分
    U->>W: 送出必要條件與偏好
    W->>API: 已驗證身分＋需求
    API->>DB: 篩選房源並讀取預分析證據
    DB-->>API: 候選、文字、圖片與版本
    API->>S: 證據＋需求＋規則版本
    S-->>API: 品質／匹配分、等級與理由
    API->>R: 候選與比較上下文
    R-->>API: 刊登價、中位數、差異與來源
    API->>DB: 保存推薦紀錄
    API-->>W: 完整推薦結果
    W-->>U: 顯示房源、原因與比較
    U->>W: 收藏／保存搜尋／加入比較
    W->>API: 寫入個人資源
    API->>DB: 驗證所有權後保存
```

## 10. API能力與開發順序

### 10.1 公開及登入能力

| 能力 | 建議路徑 | 權限 |
|---|---|---|
| 條件選項 | `GET /options` | 公開 |
| 電子郵件註冊／登入／登出 | Supabase Auth | 公開入口／Session操作 |
| 目前使用者 | `GET /me` | 登入 |
| 更新個人資料 | `PATCH /me` | 登入、本人 |
| 取得推薦 | `POST /recommendations` | 登入 |
| 推薦紀錄 | `GET /recommendation-runs/{id}` | 登入、本人 |
| 房源明細 | `GET /properties/{id}` | 登入 |
| 房源比較 | `POST /comparisons` | 登入 |
| 收藏 | `GET/POST /me/favorites`、`DELETE /me/favorites/{listing_id}` | 登入、本人 |
| 保存搜尋 | `GET/POST /me/searches`、`DELETE /me/searches/{id}` | 登入、本人 |
| 比較清單 | `GET/POST/PATCH/DELETE /me/comparison-lists` | 登入、本人 |
| 歷史 | `GET/DELETE /me/history` | 登入、本人 |

### 10.2 契約優先流程

```mermaid
flowchart LR
    P[Pydantic模型] --> BT[後端契約測試]
    BT --> TS[產生TypeScript型別]
    TS --> CK[契約同步檢查]
    CK --> FE[前端實作]
    FE --> E2E[端到端測試]
```

Pydantic為API契約來源；前端不得自行建立名稱不同的平行型別。任何契約變更必須在同一個PR更新測試、產生型別與範例回應。

## 11. 六人分工與RACI

### 11.1 固定主責

| 代號 | 主責 |
|---|---|
| P1 | 前端、租房需求者UX、登入頁與個人中心 |
| P2 | FastAPI、Auth整合、API、計分、證據整合與端到端協調 |
| P3 | 591資料、PostgreSQL、Migration、文字條件、租金比較與RLS |
| P4 | YOLO、框選標註、訓練與mAP評估 |
| P5 | EfficientNet、空間／多標籤、圖片品質與F1評估 |
| P6 | VLM、模型Adapter、效能量測、整體測試與展示備援 |
| PM | 第七位；需求決策、排程、風險、整合關卡與驗收簽核 |

### 11.2 RACI

R＝執行、A＝最終負責、C＝諮詢、I＝知會。

| 工作 | PM | P1 | P2 | P3 | P4 | P5 | P6 |
|---|---|---|---|---|---|---|---|
| 產品範圍與D項決策 | A | C | C | C | C | C | C |
| 租房需求者流程與文案 | A | R | C | I | I | I | C |
| API與共同契約 | C | C | A/R | C | C | C | C |
| Auth與Session | C | R | A/R | C | I | I | C |
| 個人資料、RLS與Migration | C | I | C | A/R | I | I | C |
| 591匯入與去重 | I | I | C | A/R | C | C | I |
| 標註總規範 | A | I | C | C | R | R | R |
| YOLO | I | I | C | C | A/R | C | C |
| EfficientNet與圖片品質 | I | I | C | C | C | A/R | C |
| VLM與模型Adapter | I | I | C | I | C | C | A/R |
| 計分與分級 | A | C | R | C | C | C | C |
| 租金比較 | A | C | C | R | I | I | C |
| 安全與權限測試 | I | C | R | R | I | I | A/R |
| 端到端與60秒測試 | A | R | R | C | C | C | R |
| 5名使用者測試 | A/R | C | C | I | I | I | C |
| 展示凍結與彩排 | A | R | R | R | R | R | R |

## 12. 第一個兩日工作坊

### 第一天上午：範圍與決策凍結

全員參加，PM主持。

1. 將主要使用者統一為「租房需求者」。
2. 確認展示所需的必要條件、偏好與結果後租金篩選欄位。
3. 刪除舊房東流程、使用者上傳與租金預測依賴。
4. 確認YOLO、EfficientNet與VLM的責任矩陣。
5. 確認Supabase Auth、單一`renter`角色與個人功能範圍。
6. 將D-01～D-12依第13節排入決策期限。

輸出：產品邊界一頁、條件清單、模型責任表、Auth範圍與決策清單。

### 第一天下午：契約與資料

| 人員 | 當日輸出 |
|---|---|
| P1 | 登入、需求、結果、比較、收藏與個人中心線框 |
| P2 | API v0、Auth Dependency、共同證據與錯誤狀態 |
| P3 | 591欄位字典、約30筆管線驗證房源、使用者資料表草案 |
| P4 | YOLO類別、框選規則與正反例 |
| P5 | 空間／多標籤類別、可視性與圖片品質草案 |
| P6 | VLM四項JSON、Adapter、測試矩陣與效能量測方式 |
| PM | 簽核欄位、狀態、第一條展示情境與未決時限 |

約30筆真實房源只用於驗證資料管線與介面，不宣稱足以訓練模型。

### 第二天上午：第一條真實垂直切片

```text
租房需求者註冊或登入
→ 選擇地區與房型
→ FastAPI驗證Session與需求
→ 從約30筆真實591房源篩選
→ 回傳房源基本資料與來源
→ Next.js顯示結果
→ 將此次查詢保存為推薦紀錄
```

驗收：使用者不需上傳照片；未登入不能保存或取得推薦紀錄；使用者A看不到使用者B的紀錄。

### 第二天下午：第一項證據

選一個容易人工確認的特徵，以`manual_gold`或固定Adapter完成：

```text
真實591照片
→ 共同證據格式
→ 狀態判定
→ 分項計分
→ 推薦原因
→ 前端顯示照片與證據
```

後續真實模型只替換證據產生器，不重寫推薦、個人資料或前端流程。

## 13. D-01～D-12決策順序

| 決策 | 最晚日期 | 主責準備 | PM簽核輸出 | 阻塞範圍 |
|---|---:|---|---|---|
| D-02 基礎／額外設備與合併項拆分 | 9/19 | P2、P4、P5 | 特徵目錄v1 | 標註與計分 |
| D-10 資料庫、圖片、API、更新與部署方式 | 9/19 | P2、P3、P6 | 技術決策紀錄 | 全部開發 |
| D-01 資料完整度60分 | 9/26 | P2、P3 | 完整度配分表 | 無偏好品質分 |
| D-03 設備移項後圖片滿分 | 9/26 | P2 | 換算公式與案例 | 個人匹配 |
| D-04 只有基礎設備偏好 | 9/26 | P2、P1 | 使用者行為與公式 | 個人匹配 |
| D-06 偏好等分與證據影響 | 9/26 | P2 | 需求60分公式 | 個人匹配 |
| D-09 相似條件、樣本門檻、差異算法 | 9/26 | P3 | 比較規則v1 | 租金比較 |
| D-12 無結果、超時與失敗行為 | 9/26 | P1、P2、P6 | 錯誤狀態表 | API與UX |
| D-05 污損、地板、老舊與低檔裝潢 | 10/3 | P5、P6 | 分析／計分邊界 | 圖片範圍 |
| D-07 多房多衛、全N/A與矛盾 | 10/3 | P2、P3 | 聚合與分母案例 | 完整計分 |
| D-08 可視性、校準與YOLO仲裁 | 10/3 | P4、P5、P6 | 證據仲裁規則 | 模型整合 |
| D-11 標註、模型與效能驗收 | 10/10 | P4、P5、P6 | 評估計畫與門檻 | 正式驗收 |

登入新增決策最晚於9/26完成：個人資料最小欄位、紀錄保存期限、刪除行為、展示帳號與正式Origin。

任何決策逾期時，相關正式計分或資料寫入不得以開發者個人假設完成；可使用明確標示的固定Fixture維持垂直切片。

## 14. 9/17～11/19里程碑

| 階段 | 日期 | 團隊交付 | 退出條件 |
|---|---|---|---|
| 0 契約凍結 | 9/17～9/19 | 資料字典、API v0、Auth範圍、模型分工、標註規範 | 六人使用相同欄位、狀態與角色 |
| 1 真實最小流程 | 9/20～9/27 | 登入、30筆591房源、必要條件、結果、推薦紀錄 | 一名租房需求者可登入並取得真實房源結果 |
| 2 資料與模型基線 | 9/28～10/11 | 完整資料管線、第一批標註、三類模型基線、個人資料CRUD | 模型可輸出共同證據；跨帳戶存取被拒絕 |
| 3 完整證據鏈 | 10/12～10/25 | Q26、文字／圖片證據、計分、推薦原因與版本追溯 | 任一分數可回查證據與規則 |
| 4 完整租房流程 | 10/26～11/8 | 兩種等級、刊登租金比較、收藏、搜尋、比較與歷史 | 六項核心功能＋帳戶功能端到端完成 |
| 5 驗收與修正 | 11/9～11/15 | 模型評估、60秒、安全測試、5名使用者測試 | AC與AUTH驗收有證據或已列風險 |
| 6 展示凍結 | 11/16～11/18 | 固定資料、模型、展示帳號、腳本、備援與三次彩排 | 三次從登入到選出房源皆成功 |
| 正式展示 | 11/19 | 租房需求者完整決策流程 | 不出現房東舊流程或租金預測 |

## 15. 每週技術協作流程

### 15.1 固定節奏

- 週一：PM確認一條垂直切片、驗收案例與本週不可變契約。
- 週二至週三：各模組實作；契約問題當日提出，不私自建立新欄位。
- 週四中午前：所有功能PR進入審查並合併main。
- 週四下午：執行完整CI、模型固定樣本與安全測試。
- 週五：使用真實591房源進行團隊展示，記錄效能、錯誤與未決項。
- 週五展示失敗的切片不得標記完成。

### 15.2 Git與PR流程

```mermaid
flowchart LR
    I[PM建立小任務與驗收] --> B[從main建立短分支]
    B --> T[先新增或更新測試]
    T --> C[完成最小變更]
    C --> L[本機檢查]
    L --> P[建立PR]
    P --> R[同領域＋整合端審查]
    R --> CI[自動測試]
    CI --> M[合併main]
    M --> S[真實房源展示驗證]
```

分支例：`feat/web-renter-requirements`、`feat/api-recommendations`、`feat/auth-session`、`feat/data-listing-normalization`、`feat/yolo-bathroom-fixtures`。

每個PR必須：

- 只處理一個可驗收問題。
- 附自動測試或模型評估結果。
- 契約變更同步更新Pydantic、TypeScript與範例。
- 模型輸出附模型版本與固定樣本結果。
- 資料庫變更附Alembic Migration與回復說明。
- Auth變更包含未登入、跨使用者與CSRF測試。
- 合併後main仍能完成最小租房需求者流程。

## 16. 自動測試與驗收流水線

### 16.1 每個PR

```text
Python格式與靜態檢查
→ pytest單元／規則測試
→ Migration與資料契約測試
→ Pydantic／TypeScript契約同步
→ Vitest前端行為測試
→ ESLint
→ Next.js production build
→ Auth與所有權安全測試
→ Playwright租房需求者端到端測試
```

### 16.2 模型PR

```text
資料切分檢查
→ 標註格式檢查
→ 固定小樣本推論
→ 模型評估報告
→ Adapter契約測試
→ 多模型不重複計分測試
→ 服務失敗狀態測試
```

大型訓練不放入一般CI；CI只跑固定小樣本推論、輸出契約與回歸案例。

### 16.3 端到端驗收

原AC-01～AC-07全部保留，另增加AUTH-01～AUTH-08。至少涵蓋：

- 未登入被導向登入且私人API回傳401。
- 使用者A不能查看或刪除使用者B資料。
- 租房需求者可設定必要條件與偏好。
- 必要條件已知不符合者被篩除。
- 無偏好顯示房源品質；有偏好顯示個人匹配。
- 租金變化不改變兩種評分。
- 模型低信心、圖片未見、無法判斷及服務失敗正確區分。
- 相似房源群組、中位數與來源可回查。
- 收藏、保存搜尋、比較與歷史只屬於本人。
- 送出需求到全部內容顯示不超過60秒。

## 17. 完整作業流程圖

```mermaid
flowchart TB
    START([專案開始]) --> ALIGN[PM確認租房需求者範圍與11/19展示]
    ALIGN --> DEC[兩日契約與標註凍結工作坊]
    DEC --> CONTRACT[資料字典、API v0、Auth與共同證據契約]
    CONTRACT --> SLICE1[登入＋30筆真實591房源最小切片]

    SLICE1 --> DATA[591離線資料管線]
    SLICE1 --> WEB[租房需求者前端]
    SLICE1 --> BACKEND[推薦API、計分與個人資料]
    SLICE1 --> LABEL[標註規範與黃金資料]

    DATA --> NORMALIZE[清理、標準化、版本與去重]
    NORMALIZE --> PROPERTY_DB[(房源資料庫)]

    LABEL --> YTRAIN[YOLO標註、訓練與評估]
    LABEL --> CTRAIN[EfficientNet標註、訓練與評估]
    LABEL --> VTEST[VLM Prompt與黃金答案評估]

    YTRAIN --> MODEL_GATE{模型核准}
    CTRAIN --> MODEL_GATE
    VTEST --> MODEL_GATE
    MODEL_GATE -->|未通過| ERROR_REVIEW[錯誤分析、修正標註或方法]
    ERROR_REVIEW --> LABEL
    MODEL_GATE -->|通過| BATCH[核准版本離線批次推論]
    PROPERTY_DB --> BATCH
    BATCH --> EVIDENCE[(共同證據與整合特徵)]

    CONTRACT --> AUTH[Supabase Auth、Session與RLS]
    AUTH --> AUTH_TEST{Auth安全測試}
    AUTH_TEST -->|失敗| AUTH_FIX[修正權限、Cookie、CSRF或限流]
    AUTH_FIX --> AUTH
    AUTH_TEST -->|通過| USER_DB[(個人收藏、搜尋、比較與歷史)]

    WEB --> QUERY[租房需求者送出需求]
    BACKEND --> QUERY
    QUERY --> FILTER[必要條件篩選]
    PROPERTY_DB --> FILTER
    EVIDENCE --> FILTER
    FILTER --> SCORE[品質／個人匹配計分]
    FILTER --> RENT[相似房源刊登租金比較]
    SCORE --> EXPLAIN[推薦原因與證據]
    RENT --> EXPLAIN
    EXPLAIN --> RESULT[顯示完整推薦結果]
    RESULT --> PERSONAL[收藏、保存搜尋、比較與歷史]
    USER_DB --> PERSONAL
    PERSONAL --> DECIDE[租房需求者選出優先看房物件]

    DECIDE --> CI[單元、契約、模型、安全與E2E測試]
    CI --> PASS{是否全部通過}
    PASS -->|否| TRIAGE[依資料、模型、API、前端或Auth分類修正]
    TRIAGE --> WEB
    TRIAGE --> BACKEND
    TRIAGE --> DATA
    TRIAGE --> LABEL
    TRIAGE --> AUTH
    PASS -->|是| PERF[60秒與5名租房需求者驗收]
    PERF --> ACCEPT{AC與AUTH驗收是否通過}
    ACCEPT -->|否| FIX[依失敗證據修正，不擴大範圍]
    FIX --> CI
    ACCEPT -->|是| FREEZE[11/16功能、資料與模型凍結]
    FREEZE --> REHEARSE[固定帳號與資料連續彩排三次]
    REHEARSE --> SHOW([11/19正式展示])
```

## 18. 展示主線與備援

正式展示主線：

```text
租房需求者登入
→ 載入已保存搜尋或建立新需求
→ 取得真實591候選
→ 顯示個人匹配與圖片／文字證據
→ 顯示相似房源刊登租金與中位數
→ 收藏一間房源
→ 將兩間房源加入比較清單
→ 在個人中心查看推薦紀錄
→ 選出優先看房物件
```

展示備援只能處理外部服務暫時失效：

- 固定展示帳號與已建立Session的替代登入步驟。
- 固定591展示資料快照。
- 已完成且有版本的模型分析結果快照。
- VLM外部服務失效時顯示「暫時無法分析」，不得改成設備不存在。
- 所有備援輸出清楚標示資料模式，不能冒充即時模型結果。

## 19. 文件自我檢查

- 使用者全程定義為租房需求者，未混入房東刊登、上傳、定價或改善流程。
- CatBoost及租金預測未出現在第一版執行路徑。
- 登入已納入架構、資料、API、分工、安全、測試與展示。
- 六位執行者與第七位PM責任明確。
- D-01～D-12均有日期、準備角色、簽核輸出與阻塞範圍。
- 模型、資料、登入、推薦、租金比較與個人功能已形成可追蹤的端到端流程。
- 未將展示Adapter當成正式模型完成證據。
- 正式程式實作仍須先依本設計撰寫逐任務實作計畫。


