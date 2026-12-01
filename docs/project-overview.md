# WOW 挖屋 專案總覽

整理日期：2026-11-13

WOW 挖屋是一個租屋搜尋網站。它從 591 同步雙北租屋刊登，用電腦視覺模型讀房源照片，把「照片裡有什麼」變成可以篩選的條件，再依使用者的需求給房源排序，並提供 AI 租屋助手回答問題。

這份文件說明專案要解決什麼問題、做了哪些功能、系統怎麼組成、為什麼選這些技術、做了哪些取捨，以及團隊怎麼開發。各技術的細節清單見 [技術總覽](./tech-stack.md)。

| 項目 | 內容 |
| --- | --- |
| 類型 | 團隊專題（多人協作） |
| 期間 | 2026-09-11 起，至 2026-11 仍持續開發 |
| 規模 | 約 550 個 commit、180 多個 Pull Request、十多位貢獻者 |
| 正式站 | `wow.idv.tw`（自架 Ubuntu 主機）；AWS 冷備站 `backup.wow.idv.tw` |
| 用戶端 | 網站（Next.js）、iOS App（SwiftUI） |

---

## 一、要解決的問題

### 找房的人遇到什麼困難

1. **條件要自己一間一間核對。** 591 的篩選欄位由房東勾選，常常沒勾或勾錯。「有沒有洗衣機」「浴室是不是乾濕分離」往往只能點開照片自己看。
2. **刊登文字和照片對不上。** 文字寫「全新裝潢」，照片看起來是老公寓；或文字沒寫，照片裡其實有冰箱。
3. **很難比較。** 開了十幾個分頁，每間的通勤距離、周邊嫌惡設施、租金是否合理，都要自己查、自己記。
4. **不知道該先去看哪幾間。** 看房很花時間，使用者需要的是「先預約哪幾間」的排序，而不是更多房源。

### 產品目標

讓租屋族勾選需求後，拿到一份**有理由的候選清單**：每間房為什麼符合、哪些條件已確認、哪些還不確定，並能和其他房源並排比較，最後決定先去看哪幾間。

### 刻意不做的事

- 不預估「合理租金」或成交價。只顯示同區、同類型刊登的**租金中位數**作為參考，並明確標示是刊登價。
- 不替房東或房客保證屋況。照片分析的結果標成「照片推估」，和刊登文字的條件分開。
- 系統內不做預約、聯絡、金流。

---

## 二、產品演進：從「租得準」到「WOW 挖屋」

專案第一版叫「租得準」，規格書收在 [`archive/`](./archive/)。過程中有幾次重要的方向調整：

| 時間 | 調整 | 原因 |
| --- | --- | --- |
| 2026-09 初 | 原規劃以內政部實價登錄 + CatBoost 預估租金 | 想回答「這個價格合不合理」 |
| 2026-09-16 | **取消租金預估**，改為相似物件刊登租金比較與中位數 | 實價登錄與 591 刊登價口徑不同，模型無法證明比「中位數」更好，也容易被誤讀成保證價格 |
| 2026-09～10 | 影像模型從 EfficientNet 多標籤分類改為 **YOLO 物件偵測** + 預訓練向量分類器 | 設備（冰箱、洗衣機）需要「在哪裡」的證據框；裝潢等級這類整體判斷用預訓練向量就夠，不必從頭訓練 |
| 2026-10 | 舊程式 `app/`、`web/`、`demo_site/` 停止開發，功能整合到 `wow_site/` | 第一版的資料模型綁在 JSON 檔案上，無法支援會員、房東、背景任務 |
| 2026-10～11 | 新增房東自刊、管理後台、AI 助手、iOS App、AWS 冷備站 | 從「展示專題」變成可以長期運作的網站 |

這段演進說明了一個原則：**模型要能被驗證才上線。** 無法用測試集證明有價值的功能（租金預估、OpenCLIP 分類），就拿掉或保留紀錄後移除。

---

## 三、主要功能

### 房客端

| 功能 | 說明 |
| --- | --- |
| 條件搜尋 | 行政區、房型、租金、坪數、樓層，以及寵物、開伙、電梯、車位等必要條件 |
| 照片推估條件 | 用 YOLO 從照片找出 17 種設備（冷氣、洗衣機、冰箱、浴缸……），可直接當篩選條件；另有裝潢等級（簡易／中等／高階）與浴室乾濕分離 |
| 地圖找房 | Google Maps 顯示房源、聚合點，依行政區定位 |
| 個人化排名 | 使用者設定在意的項目（通勤、坪數、樓層、設備……），系統計分排序並畫出雷達圖 |
| 房源詳情 | 照片、偵測框、條件依據（符合／不符合／未知）、周邊捷運／公車／YouBike 距離、嫌惡設施 |
| 比較與收藏 | 多間房源並排比較；會員可收藏 |
| AI 租屋助手 | 以 Gemini function calling 呼叫站內搜尋、比較、租金中位數、周邊設施等工具，串流回覆 |
| 會員 | 註冊、Email 驗證、忘記密碼、登入鎖定 |

### 房東端

| 功能 | 說明 |
| --- | --- |
| 自刊房源 | 房東上傳照片與資料 |
| 照片安全審核 | OpenNSFW2 先擋不當照片，不通過直接拒絕並清理 |
| 設備自動辨識 | YOLO 找出照片中的設備、分類器判斷裝潢與乾濕分離，房東確認後才刊出 |

### 管理後台

帳號與權限、操作稽核紀錄、儀表板、背景任務排程（591 同步、模型推論、資料庫備份）、首頁推廣輪播管理。

### iOS App

SwiftUI 原生 App（iOS 17+），與網站共用同一套 API：搜尋、地圖、詳情、收藏、比較、AI 助手；支援 `wow://` deep link，以及 Siri／捷徑（App Intents）直接找房、開房源、問 WOW 貓。

---

## 四、系統架構

```mermaid
flowchart LR
    user([瀏覽器])
    ios([iOS App])
    admin([管理員])

    subgraph host[正式主機 Ubuntu · systemd]
        fe[wow-frontend<br/>Next.js]
        be[wow-backend<br/>FastAPI]
        worker[wow-worker<br/>背景任務]
        pg[(PostgreSQL<br/>PostGIS · pg_trgm)]
        nsfw[NSFW 常駐程序]
        vlm[VLM 子程序<br/>SigLIP2 + DINOv2]
    end

    s3[(SeaweedFS<br/>照片 · 模型檔)]
    gemini[Gemini API]
    ext[591 · TDX · YouBike<br/>Nominatim]

    user --> fe -- "/api/* 轉送" --> be
    ios --> be
    admin --> fe
    be --> pg & s3 & gemini & nsfw & vlm
    worker --> pg & s3 & ext
```

架構可以分成三條路徑來理解：

1. **線上請求**：瀏覽器 → Next.js → FastAPI → PostgreSQL。瀏覽器只跟同一個網域溝通，`/api/*` 由 Next.js 轉給後端，因此 cookie 與 CSRF 檢查都很單純。
2. **背景資料管線**：`wow-worker` 定期從 591 同步刊登、下載照片、補座標、跑模型推論、重算交通距離。這些工作很慢，所以不放在請求裡。
3. **模型推論**：較重的模型（TensorFlow 的 NSFW、PyTorch 的 SigLIP2／DINOv2）跑在獨立程序，避免拖慢或撐爆網站主程序的記憶體。

### 後端分層

```mermaid
flowchart LR
    r[routers/<br/>HTTP 介面] --> d[deps.py<br/>依賴組裝]
    d --> s[services/<br/>商業邏輯 · 交易邊界]
    s --> p[repositories/<br/>資料存取]
    p --> db[(PostgreSQL)]
    s --> rec[recommendation/<br/>純函式比對與計分]
```

| 層 | 責任 | 為什麼這樣切 |
| --- | --- | --- |
| `routers/` | 驗證請求、回傳 Pydantic schema | 不寫商業邏輯，API 契約一目了然 |
| `deps.py` | 每個請求建一個 Session，注入 repository 與 service | 測試時可以換成假的實作 |
| `services/` | 商業邏輯，`@Transactional` 標出交易邊界 | 一個操作要嘛全部成功、要嘛全部回滾 |
| `repositories/` | SQL 查詢，Session 由外部傳入 | 不在資料層偷開交易 |
| `recommendation/`、`ranking_service.py` | 需求比對與排名的**純計算**，不碰資料庫 | 測試只要丟 dict 進去，跑得快、好驗證 |

### 591 照片如何變成網站上的條件

```mermaid
flowchart LR
    img[房源照片] --> yolo[YOLO26m<br/>設備偵測]
    img --> emb[SigLIP2 + DINOv2<br/>照片向量]
    yolo --> fac[設備標籤]
    yolo -- 馬桶／浴缸候選照 --> bath
    emb --> reno[裝潢等級分類器]
    emb --> bath[乾濕分離分類器]
    fac & reno & bath --> ui[搜尋篩選 · 詳情 · AI 助手]
```

---

## 五、技術選擇與原因

| 選擇 | 原因 | 考慮過的替代方案 |
| --- | --- | --- |
| **Next.js + React + TypeScript** | App Router 同時處理頁面與 `/api` 轉送；TypeScript 讓多人協作時 API 型別不易出錯 | 純 React SPA：需要另外處理 SEO 與跨網域 cookie |
| **FastAPI + Pydantic** | Python 能直接呼叫 ML 模型；Pydantic 自動驗證輸入、產生 OpenAPI 文件；原生支援 SSE 串流給 AI 助手 | Flask：缺少內建型別驗證與非同步串流 |
| **PostgreSQL + PostGIS + pg_trgm** | 「離捷運多遠」「附近有沒有嫌惡設施」是地理查詢，PostGIS 原生支援；pg_trgm 加二字詞索引解決中文模糊搜尋 | MySQL：地理與中文全文搜尋較弱；另架 Elasticsearch：多一套要維運的服務 |
| **SQLAlchemy 2 + Alembic** | 40 個 migration 管理 4 個 schema，多人同時改資料表也能依序套用 | 手寫 SQL 腳本：容易漏跑、順序錯 |
| **SeaweedFS（S3 相容）** | 數萬張照片不適合放資料庫；S3 介面讓備用站可直接換成 AWS S3，程式不用改 | 本機檔案系統：無法跨機器、無法換雲端 |
| **YOLO26m（Ultralytics）** | 設備判斷需要「框」作為證據，畫面上能讓使用者看到是哪裡被認出來 | EfficientNet 多標籤分類：只能給機率，沒有位置證據 |
| **SigLIP2 + DINOv2 向量 + 邏輯迴歸** | 只有約 300 間人工標註，不夠微調大模型；預訓練向量 + 簡單分類器在交叉驗證中最好（70.9%） | OpenCLIP：低 7.4 個百分點，已移除；微調：資料量不足 |
| **Gemini function calling** | 助手不憑空回答，而是呼叫站內工具查真實資料，回答有依據 | 純 RAG：無法做「放寬條件再搜一次」「比較兩間」這類動作 |
| **自架主機 + systemd** | 團隊已有主機；三個服務用 systemd 管理就夠，unit 檔進版控 | Docker／K8s：對這個規模太重 |
| **SwiftUI + App Intents** | 原生體驗、Siri 與捷徑整合；與網站共用同一套 API，不需要另寫後端 | React Native：無法深度整合 Siri |

---

## 六、工程上的取捨

| 議題 | 選擇 | 換來什麼 | 付出什麼 |
| --- | --- | --- | --- |
| 租金預估 | 不做，只給刊登中位數 | 不會誤導使用者；不必驗證無法驗證的模型 | 少了一個吸睛的功能 |
| 必要條件資料不明 | 分成「符合／不符合／未知」三組，未知不等於不符合 | 不會因房東漏勾就錯殺房源，也不會假裝確認 | 介面要多呈現一種狀態 |
| 照片推估 vs 刊登文字 | 兩個來源分開存（`source = 'vision'`），分開篩選 | 使用者知道每個條件從哪來 | 篩選條件變多 |
| 低樣本類別 | `chair` 模型有但不開放篩選 | 不讓準確率差的類別誤導使用者 | 功能清單少一項 |
| 分類器信心 | 乾濕分離用門檻 0.6，精確率 98%、召回 84% | 標出來的幾乎都對 | 有部分房源不會被標記 |
| 背景任務佇列 | 直接用 PostgreSQL 的 `FOR UPDATE SKIP LOCKED` | 不必另架 Redis／Celery，任務狀態與資料在同一個交易裡 | 吞吐量不如專門的佇列，但這個規模用不到 |
| 重模型隔離 | NSFW、VLM 跑獨立程序 | 主程序記憶體穩定，模型掛了網站不會掛 | 要多管理程序間通訊（Unix socket、子程序） |
| 模型檔管理 | 存 SeaweedFS，以 sha256 登記、部署時下載核對 | 大檔不進 Git，版本可追溯，不會載到錯的模型 | 部署多一步 `fetch_models.py` |
| 591 下架判斷 | 連續 2 次 404 才下架 | 不會因為一次網路錯誤就誤刪 | 下架會晚一輪同步才反映 |
| uvicorn worker 數 | 壓測後決定 2 個就夠 | 有數據支持，不盲目加資源 | — （壓測發現真正瓶頸是主機散熱降頻） |
| 備用站 | AWS 冷備，平時關機，手動同步 | 每月省約 US$60；架構與正式站相同，共用 runbook | 資料落差 1–2 天；切換需要人工開機 |
| 備用站功能 | 關閉偵測與房東功能 | 小機器跑得動 | 備用站只能瀏覽，不能刊登 |
| Laya Vision | 程式保留但不用於正式功能 | 可做研究比較 | 權重為非商用授權，不能上線 |

---

## 七、開發方式

### 協作流程

- **GitHub Flow**：每個功能或修正開一個分支（`feat/ios-siri`、`fix/backup-domain-image-pattern`、`docs/tech-stack`），以 Pull Request 合併回 `main`。至今約 180 多個 PR。
- **Conventional Commits**：commit 訊息以 `feat`／`fix`／`docs`／`chore`／`build` 加範圍開頭，例如 `feat(ios): …`、`fix(frontend): …`，看 log 就知道改了哪一塊。
- **文件與程式一起進版控**：設計、資料庫、API、維運、模型評估都寫在 `docs/`，並在 PR 中一起更新。

### 先寫規格再實作

第一版先完成 PRD、SRS、SAD、MVP 計畫與六人分工設計（見 [`archive/`](./archive/)），把「已確認」「待決定」「不做」分開寫清楚，再開始寫程式。後續新功能（房東自刊、驗證、儲存、偵測）也先寫 [`design/`](./design/) 文件。

### 模型開發流程

```mermaid
flowchart LR
    a[591 照片] --> b[人工標註<br/>Label Studio／自製工具]
    b --> c[以物件分組切分<br/>避免同一間跨 train/test]
    c --> d[訓練]
    d --> e[交叉驗證／test 集評估]
    e --> f{勝過現有模型?}
    f -- 否 --> b
    f -- 是 --> g[上傳模型 · 登記 sha256]
    g --> h[正式站下載核對後推論]
```

每次比較都留紀錄（[`ml/`](./ml/)），包括輸掉的模型。例如 OpenCLIP 在三項測試都輸給 SigLIP2，留下完整數據後才從程式中移除。

### 測試與驗證

| 類型 | 工具 | 範圍 |
| --- | --- | --- |
| 後端單元／整合測試 | pytest、aiosmtpd（假寄信伺服器） | 約 60 個測試檔：會員、CSRF、後台權限、背景任務、AI 助手串流、API 契約、偵測對應 |
| 前端測試 | Vitest、Testing Library | `lib/` 內的工具函式與元件 |
| iOS 測試 | XCTest | deep link、Siri intent、搜尋條件對應 |
| 壓力測試 | k6 + 伺服器端取樣 | 找出安全容量（約 20 RPS）、斷點（約 25 RPS）、比較 worker 數；結果寫成 [`loadtest/`](../loadtest/) 報告 |

純函式設計（`recommendation/`、`ranking_service.py`、`jobs/worker.py` 的單次 tick）讓核心邏輯不需資料庫就能測試。

---

## 八、專案結構

```
houseisgood/
├── wow_site/                 # ★ 正式網站
│   ├── backend/
│   │   ├── routers/          #   HTTP 介面（搜尋、房源、會員、房東、助手、後台…）
│   │   ├── services/         #   商業邏輯與交易邊界
│   │   ├── repositories/     #   資料存取
│   │   ├── models/ schemas/  #   ORM 模型、API 契約
│   │   ├── recommendation/   #   需求比對與計分（純函式）
│   │   ├── detection/        #   影像偵測，可切換 YOLO／YOLO-World／SigLIP2／Laya
│   │   ├── jobs/             #   背景任務：定義、排程、執行、告警
│   │   ├── security/         #   Argon2、Session、CSRF
│   │   └── persistence/      #   PostgreSQL、SeaweedFS、SMTP
│   ├── frontend/             #   Next.js（app/ 頁面、components/、lib/）
│   ├── alembic/              #   資料庫 migration
│   ├── scripts/              #   591 同步、推論、標註、訓練、備份、worker
│   ├── deploy/               #   systemd unit、備用站同步腳本
│   └── tests/                #   pytest
├── ios/                      # iOS App（SwiftUI、App Intents）
├── loadtest/                 # k6 壓測腳本與報告
├── docs/                     # 文件：API、DB、設計、維運、模型評估、歷史規格
├── 591_webcrawler/           # 第一版爬蟲
├── scripts/                  # 第一版資料匯入、YOLO 資料集與訓練、Label Studio 工具
├── app/ web/ demo_site/      # 第一版「租得準」程式（已停止開發）
└── docker-compose.yml        # 本機開發：PostgreSQL、Adminer、SeaweedFS
```

---

## 九、已知限制與後續方向

| 項目 | 現況 | 可能的方向 |
| --- | --- | --- |
| 裝潢等級準確率 | 70.9%，「中等」最容易和其他兩級混淆 | 增加標註、只在高信心時顯示 |
| 自訓練 YOLO26n v2 | val mAP50 0.726，尚未做獨立 test 評估 | 補 test 評估後再決定是否取代現行模型 |
| 地圖端點 | 回應約 872 KB，是最大的延遲來源 | 依縮放層級回傳聚合資料、分頁 |
| 偵測證據 | 照片偵測尚未接進「條件依據」列表 | 把偵測框與條件依據合併顯示 |
| 主機 | 壓測時 CPU 因散熱撞溫度牆 | 改善散熱或遷移主機 |
| 備用站 | 冷備、手動同步，資料落差 1–2 天 | 若需要，可改排程同步 |

---

## 延伸閱讀

- [技術總覽](./tech-stack.md)：各層技術清單與流程圖
- [API 文件](./api/wow-site-api.md)、[資料庫結構](./db/wow-site-db.md)
- [房東自刊](./design/landlord.md)、[影像偵測](./design/detection.md)、[驗證與會話](./design/auth.md)
- [照片分類器比較](./ml/classifier-evaluation.md)、[YOLO 比較](./ml/yolo-evaluation.md)
- [正式站維運](./ops/deployment.md)、[備用站維運](./ops/backup-site.md)
- [壓力測試報告](../loadtest/REPORT-2026-11-07.md)
