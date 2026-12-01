# WOW 挖屋｜用照片找房的租屋搜尋網站

![WOW 挖屋首頁](docs/screenshots/home.webp)

> 期末團隊專題 · 2026-09 ～ 2026-11 · 7 人團隊 · 約 550 個 commit、180+ 個 Pull Request
>
> 正式站：<https://wow.idv.tw>

WOW 挖屋從 591 同步雙北租屋刊登，**用電腦視覺模型讀房源照片**，把「照片裡有什麼」變成可以篩選的條件（冷氣、洗衣機、浴缸、裝潢等級、浴室乾濕分離……），再依使用者在意的項目替房源排序，並提供能呼叫站內工具的 **AI 租屋助手**。

## 解決什麼問題

| 找房時的困擾 | WOW 挖屋的做法 |
| --- | --- |
| 591 的設備欄位由房東勾選，常常漏勾、勾錯 | YOLO 從照片偵測 17 種設備，並以偵測框當作證據顯示 |
| 刊登文字和照片對不上 | 「照片推估」與「刊登文字」分開存、分開標示來源 |
| 開十幾個分頁也很難比較 | 多間房源並排比較，周邊捷運／公車／YouBike 距離與嫌惡設施一次列出 |
| 不知道該先去看哪幾間 | 依使用者權重計分排序，條件分成「符合／不符合／未知」 |

## 功能

- **房客**：條件搜尋、照片推估篩選、Google Maps 地圖找房、個人化排名（雷達圖）、房源比較與收藏、AI 租屋助手（Gemini function calling，串流回覆）、會員註冊與 Email 驗證
- **房東**：自刊房源、上傳照片自動做不當內容審核（OpenNSFW2）與設備辨識，房東確認後才刊出
- **管理後台**：帳號權限、操作稽核、儀表板、背景任務排程（591 同步、模型推論、資料庫備份）
- **iOS App**：SwiftUI 原生 App，共用同一套 API，支援 deep link 與 Siri／捷徑（App Intents）

## 畫面截圖

### 搜尋與篩選

左側可依租金、房型、行政區，以及**照片推估的裝潢等級**篩選，並設定個人化排序條件。

![搜尋頁](docs/screenshots/search.webp)

### 地圖找房

Google Maps 顯示房源聚合點，右側同步列出結果。

![地圖找房](docs/screenshots/map.webp)

### 房源詳情

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/listing-detail.webp" alt="房源基本資訊與照片"><br><sub>基本資訊、照片推估的裝潢等級</sub></td>
    <td width="50%"><img src="docs/screenshots/listing-analysis.webp" alt="WOW 挖屋分析"><br><sub>與同區同類房源比較：租金位置、優點、需注意與未確認資訊</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/listing-equipment.webp" alt="設備與家具"><br><sub>591 刊登標示與 AI 照片辨識分開呈現</sub></td>
    <td width="50%"><img src="docs/screenshots/listing-radar.webp" alt="綜合比較雷達圖"><br><sub>租金、空間、每坪租金、捷運、設備的同類百分位</sub></td>
  </tr>
</table>

### AI 租屋助手

用自然語言描述需求，助手透過 Gemini function calling 呼叫站內搜尋工具，回覆符合條件的房源與捷運距離，並直接附上房源卡片。

![AI 租屋助手](docs/screenshots/assistant.webp)

### 房源比較

最多 4 間並排比較，自動標出最低月租、最大坪數、最近捷運，可切換「只看差異」。

![房源比較](docs/screenshots/compare.webp)

## 技術架構

| 層 | 技術 |
| --- | --- |
| 前端 | Next.js 16、React 19、TypeScript、Tailwind CSS、Google Maps JS API |
| 後端 | Python、FastAPI、SQLAlchemy 2、Pydantic v2、Alembic |
| 資料庫 | PostgreSQL 18、PostGIS（地理查詢）、pg_trgm（中文模糊搜尋） |
| 物件儲存 | SeaweedFS（S3 相容） |
| AI／模型 | YOLO26m 物件偵測、SigLIP2 + DINOv2 向量 + 邏輯迴歸分類器、OpenNSFW2、Google Gemini |
| 行動端 | SwiftUI、App Intents |
| 部署 | Ubuntu、systemd、nginx；AWS EC2 冷備站 |
| 測試 | pytest、Vitest、XCTest、k6 壓力測試 |

```mermaid
flowchart LR
    user([瀏覽器]) --> fe[Next.js] -- "/api/*" --> be[FastAPI]
    ios([iOS App]) --> be
    be --> pg[(PostgreSQL<br/>PostGIS)]
    be --> s3[(SeaweedFS)]
    be --> gemini[Gemini API]
    be --> ml[模型子程序<br/>YOLO · SigLIP2 · NSFW]
    worker[背景 worker<br/>591 同步 · 推論 · 備份] --> pg & s3
```

### 照片如何變成搜尋條件

```mermaid
flowchart LR
    img[房源照片] --> yolo[YOLO26m<br/>設備偵測]
    img --> emb[SigLIP2 + DINOv2<br/>照片向量]
    yolo --> fac[設備標籤]
    emb --> reno[裝潢等級分類器]
    emb --> bath[乾濕分離分類器]
    fac & reno & bath --> ui[搜尋篩選 · 詳情 · AI 助手]
```

![YOLO 偵測前後比較](docs/ml/images/yolo/v1-before-after.jpg)

## 工程亮點

- **模型要能被驗證才上線**：原本規劃的租金預估模型無法證明比「刊登中位數」更好，因此取消；OpenCLIP 在三項測試都輸給 SigLIP2，留下完整比較紀錄後移除。見 [照片分類器比較](docs/ml/classifier-evaluation.md)、[YOLO 比較](docs/ml/yolo-evaluation.md)。
- **小樣本也能用的分類器**：只有約 300 間人工標註，改用預訓練向量 + 邏輯迴歸，乾濕分離在門檻 0.6 時精確率 98%。
- **不多架服務的背景任務佇列**：直接用 PostgreSQL `FOR UPDATE SKIP LOCKED`，不需要 Redis／Celery。
- **重模型隔離**：TensorFlow／PyTorch 模型跑在獨立程序，模型出錯不會拖垮網站。
- **用數據決定資源**：k6 壓測找出安全容量約 20 RPS，發現真正瓶頸是主機散熱降頻，而不是 worker 數。見 [壓測報告](loadtest/REPORT-2026-11-07.md)。
- **分層後端**：routers → services（交易邊界）→ repositories，推薦與計分邏輯寫成純函式，不需資料庫就能測試。

更完整的問題分析、技術選擇與取捨，請看 **[專案總覽](docs/project-overview.md)** 與 **[技術總覽](docs/tech-stack.md)**。

## 我負責的部分

本專案為 **7 人團隊協作**，我擔任 **專案經理（PM）**，負責專案規劃與文件產出，並整合前後端。

### 專案管理

- 拆解需求、規劃七人分工與 MVP 範圍，把「已確認／待決定／不做」分開寫清楚，再進入開發
- 建立並維護 GitHub repository，訂定 GitHub Flow 與 Conventional Commits 規範
- 審核與合併 Pull Request（全專案 180+ 個），處理分支衝突，維持 `main` 可建置

### 文件產出

- **第一版規格**：PRD、SRS、SAD、MVP 計畫書、技術與問題分析、七人技術執行設計
- **專案文件**：[專案總覽](docs/project-overview.md)（問題、架構、技術選擇與取捨）、[技術總覽](docs/tech-stack.md)
- **模型評估紀錄**：[照片分類器比較](docs/ml/classifier-evaluation.md)、[YOLO 比較](docs/ml/yolo-evaluation.md)、OpenCLIP 測試紀錄，作為模型上線或移除的依據

### 前後端整合

- 串接後端 API 與 Next.js 前端，例如將照片推估的**裝潢等級**、**浴室乾濕分離**從模型結果一路接到搜尋篩選條件
- 排除整合問題：AI 助手經 Next.js 代理時串流卡住、Gemini 逾時重試、合併後的建置錯誤
- 補齊前端功能：比較頁詳情彈窗、搜尋頁推廣輪播與後台管理、AI 小助手拖曳停靠、手機版版面修正

## 專案結構

```
├── wow_site/        # ★ 正式網站
│   ├── backend/     #   FastAPI（routers / services / repositories / recommendation / detection / jobs）
│   ├── frontend/    #   Next.js
│   ├── alembic/     #   資料庫 migration
│   ├── scripts/     #   591 同步、推論、訓練、備份、worker
│   └── tests/       #   pytest
├── ios/             # iOS App（SwiftUI）
├── loadtest/        # k6 壓測腳本與報告
├── docs/            # API、資料庫、設計、維運、模型評估文件
└── app/ web/ demo_site/ 591_webcrawler/   # 第一版「租得準」程式（已停止開發）
```

## 本機執行

需求：Python 3.11+、[uv](https://docs.astral.sh/uv/)、Node.js 24、Docker。

```bash
docker compose up -d db seaweedfs     # PostgreSQL、SeaweedFS（資料庫需另裝 PostGIS 擴充）
cd wow_site
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run uvicorn backend.main:app --reload    # http://127.0.0.1:8000/docs

cd frontend
npm install
npm run dev                          # http://localhost:3000
```

詳細設定（偵測模型、591 同步、SMTP、管理後台）見 [`wow_site/README.md`](wow_site/README.md)。

## 說明

- 這是從團隊私人 repository 整理出來的**公開版快照**，不含開發歷史。部署文件中的 IP、雲端資源 ID 已替換成佔位符。
- 不包含爬取的房源資料與模型權重。
- 專案由團隊共同開發，感謝所有組員的貢獻。
