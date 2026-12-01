# 圖片物件儲存（SeaweedFS）

本文件說明 WOW 挖屋的圖片如何存放：**二進位檔放物件儲存（SeaweedFS），資料庫只
存 key**。程式位於 `wow_site/backend/persistence/storage/`。

> 狀態：**已上線運作**。591 的圖片已轉存至 SeaweedFS（275,310 個物件），
> 591 房源圖片網址直接由 `lateterm.listing` 推導（見 §5）；房東房源的
> `house_image.storage_key` 由物件儲存提供圖片。
> 縮圖物件與單張即時偵測（`POST /api/detection/analyze`）的圖片來源仍是後續工作，見 §7；
> 批次偵測已改讀 SeaweedFS（`scripts/detect_house_images.py`）。

---

## 1. 為什麼不放資料庫

| 做法 | 問題 |
|---|---|
| 圖片位元組存進 PostgreSQL（`bytea`） | 資料庫暴增、備份變慢、無法用 CDN／快取 |
| 只存來源網址（現況） | 依賴 591 的外部 CDN，對方改版或下架即失效 |

因此採「**資料庫存 metadata、物件儲存存位元組**」：`wow.house_image.storage_key`
指向 SeaweedFS 內的物件。（原始 `url` 予以保留作為 fallback，見 §8 的 D5。）

## 2. 分層位置

```
wow_site/backend/
├── persistence/
│   ├── db/       關聯式資料庫（Engine、Session、UnitOfWork、@Transactional）
│   └── storage/  物件儲存（本文件）
│       ├── base.py       ObjectStorage（Protocol）+ ObjectStorageError
│       └── seaweedfs.py  SeaweedFSStorage（boto3 adapter）
├── services/     策略：選 key、縮圖、fallback
└── utils/        純函式（591 網址轉換）
```

**機制 vs 策略**：`storage` 只負責「怎麼存取物件」與「怎麼把 key 拼成網址」；
「用哪個 key、要不要縮圖、沒轉存時怎麼退回 591」屬 service。與 `persistence/db`
同一原則——service 依賴 `ObjectStorage` 這個 Protocol，不直接碰 boto3，client 由
`deps.get_object_storage()` 建立後注入。

```mermaid
flowchart LR
  LS["services/listing_service<br/>（591 房源）"]
  LS -->|"source_listing_id + position 推導"| UT["listing_service.image_url()"]
  UT -->|URL| SW[("SeaweedFS<br/>rental-images")]
  LDS["房東房源詳情"]
  LDS -->|"storage_key 有值：storage.url(key)"| ST["persistence/storage<br/>ObjectStorage"]
  ST -->|boto3| SW
  LDS -->|"storage_key 為空：fallback"| UT
  LDS -.->|metadata| DB[("PostgreSQL<br/>wow.house_image")]
```

## 3. 介面

```python
class ObjectStorage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def url(self, key: str) -> str: ...
```

- `url()` 只做字串組裝（`<S3_PUBLIC_URL>/<bucket>/<key>`），不含業務判斷。
- 失敗一律包成 `ObjectStorageError`，原始例外保留在 `__cause__`（含下載內容時
  的串流中斷）。

## 4. 設定

| 環境變數 | 預設 | 說明 |
|---|---|---|
| `S3_ENDPOINT` | `http://localhost:8333` | SeaweedFS 的 S3 gateway（後端連線用） |
| `S3_ACCESS_KEY_ID` | （空） | 空值＝匿名存取，對應 docker-compose 預設 |
| `S3_SECRET_ACCESS_KEY` | （空） | 以 `SecretStr` 保存，不會被印進 log |
| `S3_BUCKET` | `rental-images` | 線上即為此值 |
| `S3_PUBLIC_URL` | 未設定時沿用 `S3_ENDPOINT` | 瀏覽器看圖的網址前綴（可與後端連線位址不同） |

- **線上環境有帳密**（`S3_ACCESS_KEY_ID`／`S3_SECRET_ACCESS_KEY`，值見部署的
  `.env`）；匿名（unsigned）僅用於未提供帳密時，對應本機 docker-compose 的預設。
- boto3 固定使用 **path-style**（bucket 在路徑），並設 `connect_timeout=5`、
  `read_timeout=20`、`max_attempts=2`——boto3 預設值會讓一次失敗的請求卡上數十秒。
- client 由 `create_s3_client(settings)` 建立，`create_seaweedfs_storage()` 與維運
  腳本共用同一組連線參數。

本機以 `docker compose up -d seaweedfs` 啟動（見 repo 根目錄 `docker-compose.yml`）。

## 5. key 規則（定案）

物件 key 採**來源路徑**（原方案 A）：

```
<source>/<source_listing_id>/<source_listing_id>_<NNN>.<ext>
```

例：`591/10109236/10109236_001.jpg`

| 段 | 例 | 來源 |
|---|---|---|
| `<source>` | `591` | 目前唯一值（`lateterm.listing.source`） |
| `<source_listing_id>` | `10109236` | `lateterm.listing.fk_source_listing_id`（＝ `lateterm.source_listings.id`） |
| `<NNN>` | `001` | 同房源的圖片序號，3 位零填充、**從 001 起**；即圖片陣列位置（`sort_order + 1`） |
| `<ext>` | `jpg` | 上傳時已統一轉成 JPEG，與來源 `url` 的副檔名無關 |

- **`<NNN>` 不是原始檔名**：591 的 `url` 用的是 CDN 雜湊檔名（例
  `…/178979772959105703.jpg!1000x.water2.jpg`），與 key 無關。序號來自
  `lateterm.listing.images` 的陣列順序（`unnest(images) WITH ORDINALITY`），
  與舊上傳程式的 `_NNN` 同源同序。
- **`<ext>` 固定 `jpg`**：`lateterm.listing.images` 的副檔名有 jpg／png／jpeg／gif 四種
  （png 3,906、jpeg 3,505、gif 10），但 bucket 內的物件**全部**是 JPEG（實測抽樣
  12/12 的 magic number 皆為 JPEG）。改由 `url` 推導副檔名會讓那 7,421 筆對不到。
- **上限**：3 位零填充，單一房源超過 999 張會破（本庫最多 20 張／房）。
- **前提**：對齊依賴「圖片陣列順序不變」。爬蟲重排或換圖後，URL 跟著陣列順序變動。

### 為什麼選它

bucket 內**已經有**依此規則上傳的 275,274 個 591 物件（舊爬蟲的
`scripts/seaweed_upload.py` → `app/s3_storage/image_storage.py`）。改成內容雜湊
（原方案 B）等於重傳全部。

> 舊上傳程式的變數名叫 `house_id`，實際傳入的是 **`source_listing_id`**（例
> `10109236` → `wow.house.id = 3297`；`wow.house.id` 上限為 10439）。其
> `get_listing_image_urls()` 以 `prefix = f"{source}/{source_listing_id}/"` 反查
> bucket，亦為此目錄結構的佐證。

### 回填

`storage_key` 由 [`scripts/backfill_storage_key.py`](../../wow_site/scripts/backfill_storage_key.py)
依上表回填：列出 bucket 的 key，只寫入**確實存在**的物件，因此可重複執行；新圖上傳
後再跑一次即可補上。此腳本只處理 `wow.house_image`（目前為房東房源）；591 房源不需
回填，圖片網址是即時推導的。

```bash
cd wow_site
uv run python scripts/backfill_storage_key.py --dry-run   # 只統計
uv run python scripts/backfill_storage_key.py             # 寫入
```

## 6. 一致性

物件寫入**不**在 `@Transactional` 內——資料庫交易涵蓋不到物件儲存。順序固定為：

1. 先 `put()` 物件（同名 key 覆蓋，具冪等性）。
2. 成功後才在交易內寫入／更新 `storage_key`。

若第 2 步失敗，物件成為孤兒（可由清理工作回收）；反過來不會出現「資料庫指向不存在
的物件」。**不變條件**：`storage_key IS NOT NULL` ⇒ 該物件一定存在——回填腳本只寫入
bucket 內確實存在的 key。讀取端以 `storage_key is None` fallback 回原始 `url`
（§8 的 D5）。

現況（實測）：`wow.house` 已於 2026-11-03 清空，`wow.house_image` 只剩房東房源；
591 的圖片不經 `house_image`，而是由 `lateterm.listing` 即時推導。bucket 內另有 3 個
`test/*` 物件與 28 個 `landlord/*` 孤兒。

**對齊的驗證**（`sort_order` ↔ `_NNN`）：

| 層次 | 結果 |
|---|---|
| 目錄數 | bucket 10,385 ＝ `count(distinct source_listing_id)` |
| 每房源張數分布 | bucket 與 `house_image` 逐格相同（15:2107、9:793、13:778 … 18:23） |
| 位置抽查 | 8/8：`media_type = 'video_thumb'` 那一張，在 bucket 內就是該房源明顯偏小的檔（6–28KB vs 中位數 120–160KB） |

## 7. 後續

- **轉存工作（已完成）**：591 的圖片已由舊爬蟲上傳至 SeaweedFS（275,274 個物件、
  10,385 個房源目錄），可直接由 `lateterm.listing` 推導網址。日後新圖上傳後，
  591 房源不需回填 `storage_key`。
- **ETL 已移除**：`wow.house` 的 591 匯入管線自 2026-11-03 起不再存在，
  `house_image` 目前只由房東流程寫入；591 圖片改由 `lateterm.listing` 直接推導
  網址，不經 `house_image`。
- **縮圖**：預先產生或交由 SeaweedFS／CDN 產生；`wow.house_image` 需增欄位
  （`thumb_key`、`bytes`、`content_type`、`etag` 等，以 Alembic migration 加入）。
- **讀取路徑（已完成）**：房東房源詳情以 `storage.url(storage_key)` 產生網址；
  `storage_key` 為空時退回原始來源網址。591 房源的列表與詳情則直接用
  `source_listing_id` 與圖片位置組出 URL（`listing_service.image_url()`）。
  目前**還沒有縮圖物件**，因此 `thumbnail_url` 與 `url` 指向同一張原圖。
  `ObjectStorage` 由 `deps.get_object_storage()` 注入。
- **偵測的圖片來源**：批次偵測（`scripts/detect_house_images.py`）已改為直接從
  SeaweedFS 讀取 `storage_key`，不再經 591；單張即時 API
  （`POST /api/detection/analyze`）以 `DetectionRepository.image_url()`
  反查 `wow.house_image.url`。
- **相依**：`boto3` 為主要相依（預設安裝，非 extra）。

## 8. 已定案事項

| 代號 | 決策 | 理由 |
|---|---|---|
| D4 | **來源路徑**（見 §5） | bucket 已有 275,274 個 591 物件依此規則；改命名需重傳全部 |
| D5 | **保留 `house_image.url` 作為 fallback** | 原始來源 CDN 仍可用；房東圖片換圖、重排後該張會退回 `url`（§7）。收斂條件：`storage_key` 全面接手且驗證穩定後，再考慮移除 |

不受 D4／D5 影響、可先做的待辦：

- `wow.house_image` 增欄位（`thumb_key`、`bytes`、`content_type`、`etag`）的 Alembic migration。
- 縮圖策略（預先產生 vs 交給 SeaweedFS／CDN）。

原本卡在 D4／D5、現已解除：

- 回填 `storage_key` —— 已完成（§5「回填」）。
- 房東房源讀取路徑與 fallback —— 依 D5：`storage_key` 有值用 `storage.url()`，
  為空時用原始來源網址。**已完成**（見 §7）。

## 9. 模型權重（`wow-models`）

模型權重與房源圖片分開存放：獨立 bucket `wow-models`，由
`backend/persistence/storage/models.py` 下載到 `DETECTION_MODEL_DIR`
（預設 `data/models/`）。既有程式仍以本地路徑載入，不需要改任何設定。

- key：`models/<name>/<sha256前12碼>/<filename>`（內容定址、不可覆寫）。
- 檔案清單與 sha256 寫在 `models.py` 的 `ARTIFACTS`；下載後逐一驗證，
  物件被替換或下載不完整都不會被採用，且不會覆蓋原本可用的檔案。
- 下載入口：

```bash
cd wow_site
uv run python -m scripts.fetch_models           # 只補缺少或 sha256 不符的
uv run python -m scripts.fetch_models --force   # 四個檔全部重新下載
```

- nginx 只代理 `rental-images`，`wow-models` 不經網站對外。
- 注意：目前 SeaweedFS 的 S3 gateway 尚未啟用身分驗證（匿名可讀寫），
  因此以 `ARTIFACTS` 的 sha256 作為內容信任來源；仍建議儘快補上 S3
  身分驗證與 bucket policy。
