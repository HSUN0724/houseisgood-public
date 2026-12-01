# WOW挖屋｜本機網站使用說明

[591 爬蟲使用說明](./591_webcrawler/README.md)

[Label Studio 標籤清理工具](./scripts/label_studio/README.md)

## 專案簡介

本專案提供租屋房源搜尋網站，以及讀取房源資料的 API。API 預設從
PostgreSQL 資料庫讀取房源；也可以指定爬蟲匯出的 JSON 檔案，方便本機測試。

## YOLO 圖片物件偵測

專案已完成第一版 YOLO26n 房屋設備物件偵測模型的資料整理、訓練與獨立 test 集評估。完整的 Label Studio 匯出方式、資料集切分、訓練指令、逐類指標與限制，請參考 [YOLO 訓練與評估說明](./docs/ml/yolo-training.md)。

目前最佳模型位於 `runs/detect/house_v1/weights/best.pt`。模型尚未接入正式 API 與計分流程。

## 第一次設定：啟動資料庫

在專案根目錄開啟 PowerShell，安裝 API 套件、啟動 PostgreSQL，並建立資料表：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
docker compose up -d db
cd wow_site
.\.venv\Scripts\python.exe -m alembic upgrade head
```

> 資料庫結構（`wow`／`lateterm`／`app`／`rentdezhun`）統一由 `wow_site/alembic` 管理，
> 專案根目錄已不再有獨立的 `alembic.ini`／`alembic/`。
> 空的資料庫需要 PostGIS（`lateterm.mrt_stations.location` 是 `geography`）；
> `docker-compose.yml` 的 `postgres` 映像不含 PostGIS，要用本機資料庫時請改用
> `postgis/postgis` 映像，或先以 superuser 安裝 `postgis` 擴充。

Compose 設定使用本機開發用帳號密碼（`postgres`／`rent_right_dev`），資料庫連接埠只會開放給本機使用。若要連接其他資料庫，請設定 `POSTGRES_*` 環境變數。正式環境請勿使用開發用密碼。

## 取得並匯入房源

若尚未有爬蟲匯出資料，可先抓取少量房源作為測試：

```powershell
.\.venv\Scripts\python.exe -u 591_webcrawler\crawler\crawl_clean_591.py --kinds 1 --limit 3 --data-dir data\small_crawl --output-dir data\small_crawl\output
```

爬蟲完成後，將 JSON 房源資料匯入 PostgreSQL：

```powershell
.\.venv\Scripts\python.exe -m scripts.import_crawler_listings data\small_crawl\output\all_house_data_merged.json
```

重複匯入同一份資料時，程式會依 `(source, source_listing_id)` 更新既有房源，不會重複新增。

若只要匯入指定筆數（例如 100 筆），加上 `--limit`：

```powershell
.\.venv\Scripts\python.exe -m scripts.import_crawler_listings data\small_crawl\output\all_house_data_merged.json --limit 100
```

若只匯入有抓到地址或地區的房源，可加上 `--require-address`：

```powershell
.\.venv\Scripts\python.exe -m scripts.import_crawler_listings data\small_crawl\output\all_house_data_merged.json --require-address --limit 100
```

## 啟動 API 與網站

API 和前端網站需要分別在兩個 PowerShell 視窗執行，並保持兩個視窗開啟。

在第一個視窗（專案根目錄）啟動 API：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.api:app --reload
```

API 文件網址：[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

在第二個視窗啟動前端網站：

```powershell
Set-Location web
npm install
npm run dev
```

接著開啟 [http://localhost:3000](http://localhost:3000) 使用網站。

前端預設向 `http://127.0.0.1:8000/api/v1/recommendations` 查詢房源。如 API 位於其他網址，可設定 `NEXT_PUBLIC_API_BASE_URL` 變更前端 API 連線位置。

## 不使用資料庫的檔案測試模式

如需直接讀取爬蟲匯出的 JSON 檔案，而不連接 PostgreSQL，啟動 API 前先在 PowerShell 設定：

```powershell
$env:RENTAL_DATA_SOURCE = "file"
$env:RENTAL_LISTINGS_PATH = "data\small_crawl\output\all_house_data_merged.json"
.\.venv\Scripts\python.exe -m uvicorn app.api:app --reload
```

若未設定 `RENTAL_LISTINGS_PATH`，檔案模式會使用專案內附的示範資料；示範資料是虛構測試內容，不是真實房源。若 PostgreSQL 無法連線，API 會回報錯誤，不會自動改用示範資料。

## 搜尋條件說明

搜尋表單可設定關鍵字、地區、房型、租金，以及寵物、開伙、陽台、電梯、家電、床、衣櫃和車位等必要條件。勾選的條件必須全部能從爬蟲欄位或房源文字中明確確認，房源才會列入結果；明確不符合或刊登未提及的房源會排除，並分別統計。

YOLO 圖片物件偵測已有第一版基準模型，但尚未接入 API；裝潢評分與最終個人化評分公式也尚未實作。照片分析相關欄位若沒有可追溯的分析資料，不會顯示為已完成評分。
