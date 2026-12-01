# WOW 挖屋 資料庫結構（wow_site/backend）

本文件描述 `wow_site/backend` 使用的 PostgreSQL 資料庫結構：分層、連線方式、
交易邊界、資料表、欄位與關聯。內容以程式碼與 migration 為準，主要來源：

| 檔案 | 內容 |
|---|---|
| `wow_site/backend/models/house.py` | 房源、房東刊登、類別與捷運站 |
| `wow_site/backend/models/detection.py` | 影像偵測批次與結果 |
| `wow_site/backend/models/user.py` | 會員、登入與驗證 |
| `wow_site/backend/models/interaction.py` | 收藏與助手對話 |
| `wow_site/backend/models/promo.py` | 搜尋頁推廣輪播 |
| `wow_site/backend/models/renovation.py` | 裝潢等級推估 |
| `wow_site/backend/models/photo_feature.py` | 本站推估的照片特徵 |
| `wow_site/backend/models/place.py` | 在地 POI |
| `wow_site/backend/models/nimby.py` | 嫌惡設施點位 |
| `wow_site/backend/models/district.py` | 行政區邊界 |
| `wow_site/backend/models/admin.py` | 管理員、後台登入與稽核 |
| `wow_site/backend/models/admin_job.py` | 後台批次任務與排程 |
| `wow_site/backend/models/source.py` | 來源 schema 的查詢模型（只對應程式用到的欄位） |
| `wow_site/backend/models/analytics.py` | `app` schema 的推論與交通模型 |
| `wow_site/backend/repositories/listing_repository.py` | 591 搜尋、列表、詳情與地圖查詢 |
| `wow_site/backend/repositories/admin_dashboard_repository.py` | 儀表板的來源狀態與品質統計 |
| `wow_site/backend/services/transit.py` | 讀 `lateterm` 計算最近捷運／公車 |
| `wow_site/backend/persistence/db/session.py` | Engine 與 Session 工廠 |
| `wow_site/backend/persistence/db/base.py` | 宣告式基底 `Base` 與 `MetaData(schema="wow")` |
| `wow_site/backend/persistence/db/unit_of_work.py` | 交易邊界抽象（Unit of Work） |
| `wow_site/backend/persistence/db/transaction.py` | `@Transactional` 裝飾器 |
| `wow_site/backend/config/settings.py` | `DATABASE_URL` 預設值 |
| `wow_site/scripts/sync_591.py` | 591 同步；寫入 `lateterm` 三張主表與 `geocoding_cache` |
| `wow_site/scripts/ingest.py` | 591 清洗，`convert()` 產生 `listing`／`ml_listing_features` 的值 |
| `wow_site/scripts/geocode_nimby.py` | 嫌惡設施地理編碼；讀寫 `lateterm.geocoding_cache` |
| `wow_site/alembic/baseline/lateterm.sql` | `lateterm` 6 張表的 baseline DDL |
| `wow_site/alembic/baseline/app.sql` | `app` 5 張表的 baseline DDL |
| `wow_site/alembic/baseline/rentdezhun.sql` | `rentdezhun.listing_enrichments` 的 baseline DDL |
| `wow_site/alembic/versions/` | 所有 `wow` 與來源 schema 的 migration |

> 本文件以**網站的主要資料來源 `lateterm`** 為主軸：先說明 6 張來源表的關聯、
> 欄位與實際讀寫方式，再說明 `wow` schema 的網站自有資料。`app` 與
> `rentdezhun` 只描述與 `lateterm` 相接的部分。對外 HTTP API 見
> [`../api/wow-site-api.md`](../api/wow-site-api.md)。

---

## 1. 資料分層

同一個 PostgreSQL 資料庫（`wow`）內以 **schema** 區分資料的「生命週期」：

> **網站主要資料來源是 `lateterm`／`app`**：591 的搜尋、列表、詳情、地圖與
> 助手都直接讀這兩個 schema。`wow.house` 目前只給房東房源使用；
> `rentdezhun` 只有 `listing_enrichments` 會同步進資料庫，網站尚未查詢。

```
┌──────────────────────────────────────────────────────────────┐
│ lateterm   網站主要資料來源（591；網站唯讀、sync_591 寫入）    │
│                                                              │
│   來源狀態   source_listings                                  │
│   房源主體   listing                                          │
│   搜尋特徵   ml_listing_features                              │
│   批次參考   mrt_stations  geocoding_cache                    │
│   舊版處理   processed_data（目前 0 筆、網站未查詢）           │
└──────────────────────────────────────────────────────────────┘
┌──────────────────────────────────────────────────────────────┐
│ app        推論與交通（唯讀）                                  │
│                                                              │
│   影像推論   image_detections  image_rooms  listing_inference  │
│   交通       listing_transit  bus_stops                       │
└──────────────────────────────────────────────────────────────┘
┌──────────────────────────────────────────────────────────────┐
│ rentdezhun 租屋條件加值（唯讀；目前只同步、未查詢）            │
│                                                              │
│   listing_enrichments                                        │
└──────────────────────────────────────────────────────────────┘
                          │  搜尋／列表／詳情／助手直接唯讀
                          ▼
                    wow_site/backend
                          │  寫會員、收藏、助手、房東房源、後台
                          ▼
┌──────────────────────────────────────────────────────────────┐
│ wow                            網站正式資料（wow_site 擁有）   │
│                                                              │
│ 房源／房東   house  house_feature  house_image  house_text    │
│              house_facility  house_stop  house_kind           │
│              mrt_station  landlord_listing                    │
│                                                              │
│ 偵測         detection_run  image_detection                   │
│                                                              │
│ 會員         users  sessions  email_verifications              │
│              password_reset_tokens                            │
│                                                              │
│ 互動         favorite  conversation  conversation_message     │
│                                                              │
│ 推廣         promo_slide                                      │
│                                                              │
│ 搜尋衍生     listing_renovation  listing_photo_feature         │
│              place  nimby  district_boundary                  │
│                                                              │
│ 管理後台     admin_users  admin_sessions  admin_audit_log      │
│              admin_job  admin_job_definition                  │
│              admin_job_schedule  admin_job_notification       │
│              admin_worker  admin_job_edge                     │
└──────────────────────────────────────────────────────────────┘
```

`wow` schema 目前共有 **33 張業務表**（另有 `wow.alembic_version`）。

規則：

- **`lateterm` 是 591 的主資料源**：搜尋、列表、詳情、地圖與助手都直接讀
  `lateterm`（`source_listings`、`listing`、`ml_listing_features`），再搭配
  `app` 的影像推論與交通快取。
- **`source_listings` 是來源狀態的中心**：`(source, source_listing_id)` 唯一，
  `is_active` 決定是否進搜尋，`first_seen_at`／`last_seen_at`／`delisted_at`／
  `missing_count` 供上下架與儀表板使用。
- **`listing` 是房源主體**：`id` 是網站公開的 `listing_id`；
  `(source, fk_source_listing_id)` 對應 `source_listings`。
- **`ml_listing_features` 是搜尋特徵表**：以 `source_listing_fk` 一對一指向
  `source_listings.id`，**不是** `listing.id`；搜尋 join 必須經過
  `source_listings`。
- **`mrt_stations` 與 `geocoding_cache` 是獨立參考資料**：前者供
  `refresh_transit` 計算最近捷運站，後者供地理編碼腳本讀寫。
- **`processed_data` 是舊版處理結果**：仍會同步，但目前 0 筆，網站沒有查詢。
- **原始資料由爬蟲／推論流程擁有**，網站對 `lateterm`／`rentdezhun`／`app`
  唯讀；但 `sync_591` 是網站自己的同步腳本，會寫入 `lateterm` 三張主表與
  `geocoding_cache`（見 §8）。
- **正式表不建立指向來源 schema 的外鍵**；只用來源識別欄位
  `(source, source_listing_id)` 或單純的 `listing_id` 追溯。原始資料重抓或
  清空都不影響網站。
- **`wow.house` 目前只有房東房源在使用**；591 房源的 ETL 管線已於 2026-11-03
  移除（見 §7）。搜尋與房源列表改為直接讀 `lateterm`／`app`（見 §13）。
- **5 張搜尋衍生表**（`listing_renovation`、`listing_photo_feature`、`place`、
  `nimby`、`district_boundary`）由來源端批次產生，再隨同步腳本覆蓋到正式站。
- **管理後台資料不隨來源同步**：`admin_*` 與 `admin_worker` 只存在網站資料庫。

---

## 2. 概述

### 2.1 引擎與連線

- **資料庫**：PostgreSQL；主要 schema 為 `wow`，另有來源 schema
  `lateterm`／`app`／`rentdezhun`。
- **連線字串**：由 `backend/config/settings.py` 提供，預設為：

  ```
  postgresql+psycopg://<user>:<password>@<host>:5432/wow
  ```

  可用環境變數 `DATABASE_URL` 覆寫。

- **Engine**（`backend/persistence/db/session.py`）：啟用 `pool_pre_ping=True`；
  `check_same_thread` 僅在 SQLite 時加入（Postgres 為空 dict）。
- **Session 工廠**：`SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)`。
- **Schema 綁定**：`backend/persistence/db/base.py` 的 `MetaData(schema="wow")`，所有模型
  自動落在 `wow`，程式碼不需逐一標註。
- **Alembic**：唯一版本表是 `wow.alembic_version`（`version_table_schema="wow"`），
  三個來源 schema 的結構也由同一個環境管理（`20260929_01`～`03` 的 baseline，
  見 §13.4）：`lateterm` 6 張表、`app` 5 張表、`rentdezhun` 1 張表。
  目前 head 為 `20261105_05`。爬蟲專案原本的 `lateterm.alembic_version` 已由
  `20261105_03` 移除。
- **PostGIS**：安裝在 `lateterm` schema；`lateterm.mrt_stations.location` 是
  由 `latitude`／`longitude` 產生的 `geography(Point,4326)` generated column，
  `wow.mrt_station.location`、`wow.nimby.location`、
  `wow.district_boundary.geometry` 也使用其型別。
- **pg_trgm**：安裝在 `wow` schema，供 `wow.place.search_text` 的 GIN trigram
  索引使用。

### 2.2 Session 與交易邊界

- **每個請求一個 Session**：`backend/deps.py` 的 `get_session()` 以
  `with SessionLocal() as session:` 建立並以 `yield` 交給依賴注入；刻意宣告為
  同步函式，讓 FastAPI 在 threadpool 執行，避免同步 Session 開在 event loop 上。
- **Unit of Work**（`backend/persistence/db/unit_of_work.py`）：交易擁有者是 UoW，而非
  repository。`UnitOfWork` 為 `Protocol`（`commit()`／`rollback()`），實作
  `SqlAlchemyUnitOfWork` 包住一個 Session。service 只依賴此 Protocol，不 import
  SQLAlchemy。
- **`@Transactional`**（`backend/persistence/db/transaction.py`）：標記 service 方法的交易
  邊界。被裝飾的方法必須是持有 `uow` 屬性的物件（慣例上是 service）的方法；
  正常結束時 `commit()`，例外時 `rollback()` 後重拋。
  **限制**：不支援巢狀交易，巢狀呼叫時內層會先行 commit。

### 2.3 分層與資料存取

```
routers/      HTTP 介面
deps.py       建立 Session 並注入 repository / service
services/     商業邏輯與交易邊界（@Transactional）
repositories/ 資料存取，接收顯式傳入的 Session
models/       ORM 模型（共用 persistence/db/base.py 的 Base）
persistence/db/  Engine、SessionLocal、Base、交易裝飾器
```

---

## 3. ER 圖

### 3.1 來源 schema（`lateterm`）— 主資料源

591 房源的搜尋、列表、詳情、地圖與助手都從這裡開始。`source_listings` 是來源
狀態的中心，`listing` 是房源主體，`ml_listing_features` 是搜尋用的結構化特徵；
`mrt_stations`、`geocoding_cache` 是獨立參考資料，`processed_data` 是舊版處理
結果。完整的欄位說明見 §5.1～§5.6。

#### 3.1.1 核心關聯（真實外鍵）

```mermaid
erDiagram
    source_listings ||--o| listing : "source + fk_source_listing_id"
    source_listings ||--o| ml_listing_features : "id = source_listing_fk"
    source_listings ||--o| processed_data : "source + source_listing_id"
    source_listings ||--o| listing_enrichments : "id = source_listing_id"

    source_listings {
        bigint id PK
        varchar source
        bigint source_listing_id
        integer kind
        date source_history_date
        timestamptz first_seen_at
        timestamptz last_seen_at
        boolean is_active
        timestamptz delisted_at
        integer missing_count
    }

    listing {
        bigint id PK
        text source
        bigint fk_source_listing_id FK
        text source_url
        text title
        integer rent
        integer kind
        text pattern_text
        text sqm_text
        text floor_text
        text full_address
        text_array images
        date upload_date
        timestamptz crawled_time
        double latitude
        double longitude
        varchar geocode_status
        varchar geocode_source
        varchar geocode_precision
        text description
        text rental_period
        text deposit
        text management_fee
        text water_fee
        text electricity_fee
        text rent_includes
        text service_fee
        text parking_fee
    }

    ml_listing_features {
        bigint id PK
        bigint source_listing_fk FK
        smallint kind
        varchar layout_type
        smallint bedrooms
        smallint living_rooms
        smallint bathrooms
        double area_ping
        double rent_per_ping
        varchar district
        varchar road
        integer nearest_mrt_distance_m
        integer nearest_bus_distance_m
        boolean has_mrt
        varchar mrt_distance_bucket
        boolean has_refrigerator
        boolean has_washing_machine
        boolean has_tv
        boolean has_air_conditioner
        boolean has_water_heater
        boolean has_bed
        boolean has_wardrobe
        boolean has_cable
        boolean has_internet
        boolean has_gas
        boolean has_sofa
        boolean has_table
        boolean has_balcony
        boolean has_elevator
        boolean has_parking
        smallint facility_score
        smallint balcony_count
        boolean pet_allowed
        boolean cooking_allowed
        smallint rental_period_months
        date upload_date
    }

    processed_data {
        text source
        bigint fk_source_listing_id
        varchar district
        integer rent
        date upload_date
    }

    listing_enrichments {
        bigint source_listing_id PK
        text rental_type
        text gender_restriction
        text rent_subsidy_status
        text household_registration_status
        text tax_reporting_status
        integer monthly_management_fee
        integer monthly_fixed_parking_fee
        timestamptz created_at
        timestamptz updated_at
    }

    geocoding_cache {
        bigint id PK
        varchar provider
        text query_address
        double latitude
        double longitude
        text matched_address
        varchar precision
        varchar status
        timestamptz created_at
        timestamptz updated_at
    }

    mrt_stations {
        bigint id PK
        varchar operator
        varchar station_key
        varchar name_zh
        double latitude
        double longitude
        geography location
        varchar source
        timestamptz updated_at
    }
```

關聯與 key 的方向（以 `alembic/baseline/lateterm.sql` 為準）：

- `source_listings`：PK `id`；`UNIQUE (source, source_listing_id)`。
  `source_listing_id` 是 591 的原始房源 ID。
- `listing`：PK `id`（網站公開的 `listing_id`）；
  `UNIQUE (source, fk_source_listing_id)`；
  複合 FK `(source, fk_source_listing_id)` → `source_listings (source, source_listing_id)`。
- `ml_listing_features`：PK `id`；`UNIQUE (source_listing_fk)`（1:1）；
  FK `source_listing_fk` → `source_listings.id`，**不是** `listing.id`。
- `processed_data`：`UNIQUE (source, fk_source_listing_id)`；複合 FK
  `(source, fk_source_listing_id)` → `source_listings (source, source_listing_id)`。
  這是舊版結構，目前 0 筆。
- `listing_enrichments` 實際位於 `rentdezhun` schema：PK/FK
  `source_listing_id` → `source_listings.id`，`ON DELETE RESTRICT`。目前只同步、
  網站未查詢。
- `mrt_stations`：PK `id`；`UNIQUE (operator, station_key)`；
  `location` 是由 `latitude`／`longitude` 產生的 `geography(Point,4326)`，
  另有 GiST 索引 `idx_mrt_stations_location`。
- `geocoding_cache`：PK `id`；`UNIQUE (provider, query_address)`。
  `mrt_stations` 與 `geocoding_cache` 沒有對外關聯。

> **複合鍵與程式 join 的差異**：DDL 的 FK 是
> `(source, fk_source_listing_id)`，但 `ListingRepository._join_features()` 目前
> 只用 `source_listing_id = fk_source_listing_id` 對應 `source_listings`，沒有帶
> `source`。目前所有資料的 `source` 都是 `591`，所以結果正確；若未來混入其他
> 來源，這個 join 需要補上 `source`，也才用得到
> `(source, source_listing_id)` 複合唯一索引。

#### 3.1.2 跨 schema 邏輯關聯（沒有外鍵）

`app.*`、`wow.listing_*`、`wow.favorite` 與 `wow.conversation.context_ids`
都以 `listing.id` 對應，但**不建立跨 schema 外鍵**，避免來源同步被擋住。

```mermaid
erDiagram
    listing ||--o{ app_image_detections : "listing_id"
    listing ||--o| app_listing_inference : "listing_id"
    listing ||--o| app_listing_transit : "listing_id"
    listing ||--o{ wow_favorite : "listing_id"
    listing ||--o| wow_listing_renovation : "listing_id"
    listing ||--o{ wow_listing_photo_feature : "listing_id"
    listing ||--o{ wow_conversation : "context_ids[]"
    mrt_stations ||--o{ app_listing_transit : "mrt_station_key"
    app_bus_stops ||--o{ app_listing_transit : "bus_stop_uid"

    listing {
        bigint id PK
    }

    app_image_detections {
        bigint listing_id PK
        smallint position PK
        varchar label PK
        double confidence
    }

    app_listing_inference {
        bigint listing_id PK
        timestamptz inferred_at
        integer image_count
        varchar model
    }

    app_listing_transit {
        bigint listing_id PK
        varchar mrt_station_key
        text mrt_station_name
        integer mrt_distance_m
        varchar bus_stop_uid
        text bus_stop_name
        integer bus_distance_m
        timestamptz computed_at
    }

    app_bus_stops {
        varchar stop_uid PK
        varchar stop_id
        text name
        double latitude
        double longitude
    }

    wow_favorite {
        bigint user_id PK
        bigint listing_id PK
        timestamptz created_at
    }

    wow_listing_renovation {
        bigint listing_id PK
        text tier
        double p_basic
        double p_standard
        double p_premium
    }

    wow_listing_photo_feature {
        bigint listing_id PK
        smallint position PK
        text label PK
        double confidence
    }

    wow_conversation {
        integer id PK
        bigint user_id
        bigint_array context_ids
    }

    mrt_stations {
        bigint id PK
        varchar station_key
        varchar name_zh
        double latitude
        double longitude
    }
```

- `app.image_detections`、`app.image_rooms`、`app.listing_inference` 由推論批次
  寫入；`app.listing_transit` 由 `refresh_transit` 用 `lateterm.listing`、
  `lateterm.mrt_stations` 與 `app.bus_stops` 計算後寫入。
- `wow.favorite`、`wow.listing_renovation`、`wow.listing_photo_feature` 只存
  `listing_id`；`wow.conversation.context_ids` 是 `bigint[]`，也只存 id。
- `lateterm.spatial_ref_sys` 是 PostGIS 系統表，不畫入。

### 3.2 房源、房東與會員

```mermaid
erDiagram
    house_kind ||--o{ house : "kind"
    house ||--o| house_feature : "1:1"
    house ||--o{ house_text : "1:N"
    house ||--o{ house_facility : "1:N"
    house ||--o{ house_image : "1:N"
    house ||--o{ house_stop : "1:N"
    house ||--o| landlord_listing : "房東刊登"
    users ||--o{ landlord_listing : "owner"
    detection_run ||--o{ image_detection : "run"
    detection_run ||--o{ landlord_listing : "analysis_run"
    users ||--o{ sessions : "登入"
    users ||--o{ password_reset_tokens : "重設密碼"
    users ||--o{ favorite : "收藏"
    users ||--o{ conversation : "助手對話"
    conversation ||--o{ conversation_message : "訊息"

    house {
        bigint id PK
        text source
        bigint source_listing_id
        boolean is_active
        smallint kind FK
        integer rent
        date upload_date
    }

    landlord_listing {
        bigint house_id PK
        bigint owner_user_id FK
        uuid request_key
        text status
        text analysis_status
    }
```

`wow.mrt_station` 為獨立參考資料（供匯入腳本與空間查詢）；`house_stop` 則是
`refresh_transit` 從 `lateterm.mrt_stations` 計算後寫入房東房源。搜尋衍生表
（`listing_renovation`、`listing_photo_feature`）以 `listing_id` 對應
`lateterm.listing.id`，`favorite.listing_id` 與 `conversation.context_ids` 也
只存 id；這些都**不設跨 schema 外鍵**。`email_verifications` 以 `email` 對應
會員，註冊完成前就可能寫入，因此也不設 `users` 外鍵。

### 3.3 管理後台與批次任務

```mermaid
erDiagram
    admin_users ||--o{ admin_sessions : "登入"
    admin_users ||--o{ admin_job : "requested_by"
    admin_users ||--o{ admin_job_definition : "created_by/updated_by"
    admin_users ||--o{ admin_job_schedule : "updated_by"
    admin_users ||--o{ admin_job_notification : "created_by"
    admin_job_definition ||--o{ admin_job : "job_key（邏輯關聯）"
    admin_job_definition ||--o{ admin_job_schedule : "job_key"
    admin_job_definition ||--o{ admin_job_notification : "job_key"
    admin_job_definition ||--o{ admin_job_edge : "from_key"
    admin_job_definition ||--o{ admin_job_edge : "to_key"
    admin_job ||--o{ admin_job : "triggered_by_job_id"

    admin_job {
        bigint job_id PK
        integer job_key
        text status
        text runner
        jsonb params
        integer chain_depth
    }

    admin_job_definition {
        integer job_key PK
        text script
        text runner
        boolean enabled
    }
```

`admin_job.job_key` 與 `admin_job_schedule.job_key` **沒有外鍵**：任務定義被刪除後，
歷史執行紀錄與排程列仍要保留或由服務層處理。`admin_job_edge`、通知收件人則對
`admin_job_definition` 設 `ON DELETE CASCADE`。

---

## 4. 資料表一覽

### 4.1 來源 schema（`lateterm`）

591 搜尋與詳情的主要資料表。網站直接讀取前三張；`mrt_stations` 與
`geocoding_cache` 由批次使用；`processed_data` 只同步、未查詢。

| 資料表 | 角色 | 主鍵／唯一鍵 | 寫入者 | 網站讀取 |
|---|---|---|---|---|
| `source_listings` | 來源刊登狀態 | `id`；`(source, source_listing_id)` 唯一 | `sync_591` scan／verify | ✔ |
| `listing` | 591 房源主體 | `id`；`(source, fk_source_listing_id)` 唯一；複合 FK → `source_listings` | `sync_591` import-new／scan／images／geocode | ✔ |
| `ml_listing_features` | 搜尋用結構化特徵 | `id`；`source_listing_fk` 唯一；FK → `source_listings.id` | `sync_591` import-new | ✔ |
| `mrt_stations` | 捷運站參考資料 | `id`；`(operator, station_key)` 唯一 | 爬蟲／匯入腳本 | 批次（`refresh_transit`） |
| `geocoding_cache` | 地理編碼快取 | `id`；`(provider, query_address)` 唯一 | `sync_591` geocode／`geocode_nimby` | 批次 |
| `processed_data` | 舊版處理結果 | `(source, fk_source_listing_id)` 唯一；複合 FK → `source_listings` | 來源批次 | ✘（目前 0 筆） |

### 4.2 房源、房東與偵測

| 資料表 | 角色 | 主鍵／唯一鍵 | 寫入者 |
|---|---|---|---|
| `house` | 房源主體 | `id`；`(source, source_listing_id)` 唯一 | 房東刊登 service |
| `house_feature` | 結構化特徵（1:1） | `house_id`（FK → `house`） | 房東刊登 service |
| `house_image` | 房源圖片 | `(house_id, sort_order)` | 房東刊登 service |
| `house_text` | 分類文字 | `(house_id, category, sort_order)` | 房東刊登 service |
| `house_facility` | 設備標籤 | `(house_id, source, sort_order)` | 房東表單／影像投影 |
| `house_stop` | 鄰近站點 | `(house_id, mode, sort_order)` | 房東房源由 `refresh_transit` 批次寫入 |
| `house_kind` | 房源類別字典 | `code` | 初始化／migration |
| `mrt_station` | 捷運站參考資料 | `id`；`(operator, station_key)` 唯一 | 初始化／migration |
| `landlord_listing` | 房東刊登資料 | `house_id`；`(owner_user_id, request_key)` 唯一 | 房東刊登 service |
| `detection_run` | 偵測批次 | `run_id` | 偵測批次 |
| `image_detection` | 每張圖的偵測結果 | `(run_id, storage_key)` | 偵測批次 |

### 4.3 會員、互動與推廣

| 資料表 | 角色 | 主鍵／唯一鍵 | 寫入者 |
|---|---|---|---|
| `users` | 會員帳號 | `user_id`；`lower(email)` 唯一 | 會員 service |
| `sessions` | 會員登入會話 | `session_id`；`token_hash` 唯一 | 會員 service |
| `email_verifications` | 註冊 Email 驗證 | `id`；`email` 唯一 | 會員 service |
| `password_reset_tokens` | 重設密碼憑證 | `token_id`；`token_hash` 唯一 | 會員 service |
| `favorite` | 會員收藏 | `(user_id, listing_id)` | 收藏 service |
| `conversation` | 助手對話 | `id` | 助手 service |
| `conversation_message` | 對話訊息 | `id` | 助手 service |
| `promo_slide` | 搜尋頁推廣輪播 | `promo_id` | 後台推廣管理 |

### 4.4 搜尋衍生資料

| 資料表 | 角色 | 主鍵／唯一鍵 | 寫入者 |
|---|---|---|---|
| `listing_renovation` | 裝潢等級推估 | `listing_id` | `classify_renovation.py`，同步覆蓋 |
| `listing_photo_feature` | 照片特徵（乾濕分離） | `(listing_id, position, label)` | `classify_bathroom.py`，同步覆蓋 |
| `place` | 在地 POI | `id` | `import_places.py`，同步覆蓋 |
| `nimby` | 嫌惡設施點位 | `id` | `load_nimby.py`，同步覆蓋 |
| `district_boundary` | 行政區邊界 | `name` | `import_district_boundaries.py`，同步覆蓋 |

### 4.5 管理後台

| 資料表 | 角色 | 主鍵／唯一鍵 | 寫入者 |
|---|---|---|---|
| `admin_users` | 管理員帳號 | `admin_id`；`lower(email)` 唯一 | 後台帳號 service |
| `admin_sessions` | 管理員登入會話 | `session_id`；`token_hash` 唯一 | 後台登入 service |
| `admin_audit_log` | 後台稽核紀錄 | `audit_id` | 後台服務 |
| `admin_job` | 每一次批次執行 | `job_id` | 後台／worker |
| `admin_job_definition` | 任務目錄 | `job_key` | 後台任務管理 |
| `admin_job_schedule` | 任務排程 | `job_key` | 後台任務管理／worker |
| `admin_job_notification` | 失敗通知收件人 | `(job_key, email)` | 後台任務管理 |
| `admin_worker` | worker 心跳 | `worker_id` | worker |
| `admin_job_edge` | 任務前置關係 | `(from_key, to_key)`；`to_key` 唯一 | 後台任務管理 |

> `wow.alembic_version` 只記錄 migration 版本，不屬於業務資料表。
>
> `lateterm` 的 6 張表列於 §4.1；`app`／`rentdezhun` 的使用狀態見 §13.1.3。
> 各來源表的完整欄位見 §5.1～§5.6。

---

## 5. 欄位明細

型別以 ORM 模型與 migration 定義為準（SQLAlchemy 型別 → 底層欄位型別）。
`lateterm` 的欄位以 `alembic/baseline/lateterm.sql` 為準；`backend/models/source.py`
只對應程式實際用到的欄位，沒列在 ORM 的欄位仍然存在，只是網站目前不讀。

### 5.1 `lateterm.listing`（591 房源主體）

PK `id`；`UNIQUE (source, fk_source_listing_id)`；複合 FK
`(source, fk_source_listing_id)` → `source_listings (source, source_listing_id)`。
`id` 就是網站公開的 `listing_id`，`app.*`、`wow.favorite` 與搜尋衍生表都用它。

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `id` | `bigint`（identity, PK） | ✔ | 公開 `listing_id`；搜尋、詳情、收藏、比較 |
| `title` | `text` | — | 卡片／詳情標題；關鍵字搜尋 |
| `source_url` | `text` | ✔ | 591 原始頁面；卡片與詳情連結 |
| `rent` | `integer` | — | 月租；搜尋範圍、排序、卡片 |
| `identity_text` | `text` | — | 身分限制原文；網站未讀（由 `ml_listing_features.allow_*` 承接） |
| `sqm_text` | `text` | — | 坪數原文；網站未讀（以 `area_ping` 為準） |
| `floor_text` | `text` | — | 樓層原文；網站未讀（以樓層欄位為準） |
| `full_address` | `text` | — | 詳情地址、儀表板、地理編碼 |
| `transportation_text` | `text[]` | — | 591 交通分類原文；網站未讀 |
| `activity_text` | `text[]` | — | 591 生活機能分類原文；網站未讀 |
| `education_text` | `text[]` | — | 591 學區分類原文；網站未讀 |
| `facility_text` | `text[]` | — | 591 設備原文；網站未讀（由 `ml_listing_features` 旗標承接） |
| `pet_text` | `text` | — | 寵物原文；網站未讀（以 `pet_allowed` 為準） |
| `cook_text` | `text` | — | 開伙原文；網站未讀（以 `cooking_allowed` 為準） |
| `rental_period` | `text` | — | 租期原文；詳情頁顯示 |
| `description` | `text` | — | 房源描述；詳情頁、關鍵字搜尋 |
| `upload_text` | `text` | — | 上架日期原文；網站未讀（以 `upload_date` 為準） |
| `upload_date` | `date` | — | 上架日期；詳情與 `newest` 排序 |
| `crawled_time` | `timestamptz` | — | 詳情頁最後爬取時間；儀表板判斷同步是否停擺 |
| `kind` | `integer` | — | 591 房型代碼；搜尋篩選、卡片 |
| `source` | `text` | — | 來源代碼；`sync_591` 寫入 `591`，複合鍵的一部分 |
| `images` | `text[]` | — | 圖片 URL 陣列；卡片張數、詳情圖片（順序即 `position`） |
| `fk_source_listing_id` | `bigint` | ✔ | 591 原始房源 ID；對應 `source_listings.source_listing_id` |
| `pattern_text` | `text` | — | 格局原文；網站未讀（以 `bedrooms`／`living_rooms`／`bathrooms` 為準） |
| `latitude` | `double precision` | — | 地圖、詳情、交通距離計算 |
| `longitude` | `double precision` | — | 地圖、詳情、交通距離計算 |
| `geocode_status` | `varchar(20)` | — | 地理編碼結果（`matched`／`not_found`）；網站未讀 |
| `geocode_source` | `varchar(30)` | — | 地理編碼來源；詳情頁判斷座標是否精確 |
| `geocode_precision` | `varchar(30)` | — | 地理編碼精確度；詳情頁「大約位置」判斷 |
| `deposit` | `text` | — | 押金原文；詳情頁費用 |
| `management_fee` | `text` | — | 管理費原文；詳情頁費用 |
| `water_fee` | `text` | — | 水費原文；詳情頁費用 |
| `electricity_fee` | `text` | — | 電費原文；詳情頁費用 |
| `rent_includes` | `text` | — | 租金包含項目；詳情頁費用 |
| `service_fee` | `text` | — | 服務費原文；詳情頁費用 |
| `parking_fee` | `text` | — | 車位費原文；詳情頁費用 |

寫入者（`scripts/sync_591.py`）：

- `scan`：只更新 `rent`（列表頁看到新租金時）。
- `import-new`：以 `(source, fk_source_listing_id)` upsert 整筆刊登。
- `images`：上傳 SeaweedFS 後改寫 `images`。
- `geocode`：寫入 `latitude`／`longitude`／`geocode_status`／`geocode_source`。
- 外部爬蟲也可能寫入同一批欄位；網站只讀。

索引：PK `id`、`UNIQUE (source, fk_source_listing_id)`，加上
`ix_listing_default_sort`（`rent, upload_date DESC NULLS LAST, id`，`INCLUDE
(fk_source_listing_id)`）。baseline 原本沒有排序索引，`search()` 的預設排序
（租金 → 上架日期 → id）每次都要 Seq Scan 4 萬列再 top-N 排序；這顆索引讓
查詢變成 Index Only Scan（PROD 實測 85–105 ms → 55 ms），`INCLUDE` 帶上
join 需要的 `fk_source_listing_id`，少了它 planner 不會選用。

### 5.2 `lateterm.source_listings`（來源刊登狀態）

PK `id`；`UNIQUE (source, source_listing_id)`。這是上下架的中心表：搜尋只收
`is_active = true` 的刊登；已下架房源仍可從收藏與詳情頁開啟。

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `id` | `bigint`（identity, PK） | ✔ | 內部 ID；`ml_listing_features.source_listing_fk` 指向它 |
| `source` | `varchar(50)` | ✔ | 來源代碼；目前為 `591` |
| `source_listing_id` | `bigint` | ✔ | 591 原始房源 ID；與 `listing.fk_source_listing_id` 對應 |
| `kind` | `integer` | — | 列表頁的房型；`sync_591` 寫入，網站未讀 |
| `source_history_date` | `date` | — | 列表頁的歷史日期；`sync_591` 保留，網站未讀 |
| `first_seen_at` | `timestamptz` | ✔ | 第一次看到此刊登；儀表板「今日新增」 |
| `last_seen_at` | `timestamptz` | ✔ | 最後一次看到；儀表板「同步是否停擺」 |
| `is_active` | `boolean` | ✔ | 是否上架；搜尋、排名、雷達、租金中位數的必備條件 |
| `delisted_at` | `timestamptz` | — | 下架時間；儀表板「今日下架」 |
| `missing_count` | `integer` | ✔ | 連續沒看到的次數；累計 2 次才下架 |

寫入者與狀態轉換（`sync_591`）：

- `scan`：以 `(source, source_listing_id)` upsert；新刊登寫入 `first_seen_at`，
  每次掃描更新 `last_seen_at`、`is_active = true`、`delisted_at = NULL`、
  `missing_count = 0`。
- `verify`：詳情頁存活時重設 `missing_count`／`is_active`／`delisted_at`，並更新
  `last_seen_at`；連續 2 次 404（`ingest.next_state`）才設 `is_active = false`
  並寫 `delisted_at`。
- 程式 join 只用 `source_listing_id`，沒有帶 `source`；目前所有資料都是 `591`。

### 5.3 `lateterm.ml_listing_features`（搜尋用結構化特徵）

PK `id`；`UNIQUE (source_listing_fk)`（與 `source_listings` 1:1）；
FK `source_listing_fk` → `source_listings.id`，**不是** `listing.id`。
`sync_591` 的 `import-new` 會把 `ingest.convert()` 的結果寫進來。

**識別與關聯**

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `id` | `bigint`（identity, PK） | ✔ | 特徵列 ID |
| `source_listing_fk` | `bigint`（FK, UNIQUE） | ✔ | 指向 `source_listings.id`；搜尋 join 的鍵 |

**房型、格局與坪數**

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `kind` | `smallint` | — | 房型代碼；網站以 `listing.kind` 為準 |
| `layout_type` | `varchar(30)` | — | `standard`／`suite`／`shared_suite`／`shared_room`；獨立套房只留 `suite` |
| `bedrooms` | `smallint` | — | 房數；篩選、卡片、雷達 |
| `living_rooms` | `smallint` | — | 廳數；篩選、卡片 |
| `bathrooms` | `smallint` | — | 衛數；篩選、卡片 |
| `rent` | `integer` | — | 來源租金；網站以 `listing.rent` 為準 |
| `area_ping` | `double precision` | — | 坪數；面積篩選、卡片、雷達 |
| `rent_per_ping` | `double precision` | — | 每坪租金；網站未讀（服務層自行計算） |

**樓層**

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `floor_type` | `varchar(30)` | — | 樓層類型；ORM 有對應，目前未讀 |
| `current_floor_start` | `smallint` | — | 所在樓層起；卡片／詳情 |
| `current_floor_end` | `smallint` | — | 所在樓層迄；ORM 有對應，目前未讀 |
| `total_floor` | `smallint` | — | 總樓層；卡片／詳情 |
| `floor_ratio` | `double precision` | — | 樓層比例；ORM 有對應，目前未讀 |
| `is_basement` | `boolean` | — | 地下室；ORM 有對應，目前未讀 |
| `is_rooftop_addition` | `boolean` | — | 頂樓加蓋；ORM 有對應，目前未讀 |
| `is_whole_building` | `boolean` | — | 整棟；ORM 有對應，目前未讀 |

**區位、交通與學區**

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `district` | `varchar(30)` | — | 行政區；搜尋篩選、卡片、儀表板 |
| `road` | `varchar(100)` | — | 路名；網站未讀 |
| `nearest_mrt_distance_m` | `integer` | — | 最近捷運距離；房東卡片使用，591 以 `app.listing_transit` 為準 |
| `nearest_bus_distance_m` | `integer` | — | 最近公車距離；房東卡片使用，591 以 `app.listing_transit` 為準 |
| `has_mrt` | `boolean` | — | 是否有捷運；批次特徵，網站未讀 |
| `mrt_distance_bucket` | `varchar(20)` | — | 捷運距離分級；批次特徵，網站未讀 |
| `shopping_center_count` | `smallint` | — | 商圈數量；網站未讀 |
| `restaurant_count` | `smallint` | — | 餐廳數量；網站未讀 |
| `elementary_school_count` | `smallint` | — | 國小數量；網站未讀 |
| `middle_school_count` | `smallint` | — | 國中數量；網站未讀 |
| `college_count` | `smallint` | — | 大專數量；網站未讀 |
| `nearest_elementary_school_distance_m` | `integer` | — | 最近國小距離；網站未讀 |
| `nearest_middle_school_distance_m` | `integer` | — | 最近國中距離；網站未讀 |
| `nearest_college_distance_m` | `integer` | — | 最近大專距離；網站未讀 |

**設備旗標**

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `has_refrigerator` | `boolean` | — | 冰箱；設備篩選與卡片 |
| `has_washing_machine` | `boolean` | — | 洗衣機；設備篩選與卡片 |
| `has_tv` | `boolean` | — | 電視；設備篩選與卡片 |
| `has_air_conditioner` | `boolean` | — | 冷氣；設備篩選與卡片 |
| `has_water_heater` | `boolean` | — | 熱水器；設備篩選與卡片 |
| `has_bed` | `boolean` | — | 床；設備篩選與卡片 |
| `has_wardrobe` | `boolean` | — | 衣櫃；設備篩選與卡片 |
| `has_cable` | `boolean` | — | 第四台；設備篩選與卡片 |
| `has_internet` | `boolean` | — | 網路；設備篩選與卡片 |
| `has_gas` | `boolean` | — | 天然瓦斯；設備篩選與卡片 |
| `has_sofa` | `boolean` | — | 沙發；設備篩選與卡片 |
| `has_table` | `boolean` | — | 桌椅；設備篩選與卡片 |
| `has_balcony` | `boolean` | — | 陽台；設備篩選與卡片 |
| `has_elevator` | `boolean` | — | 電梯；設備篩選與卡片 |
| `has_parking` | `boolean` | — | 車位；設備篩選與卡片 |

**條件與其他**

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `allow_student` | `boolean` | — | 可租學生；來源特徵，網站未讀 |
| `allow_worker` | `boolean` | — | 可租上班族；來源特徵，網站未讀 |
| `allow_family` | `boolean` | — | 可租家庭；來源特徵，網站未讀 |
| `facility_score` | `smallint` | — | 設備分數；網站未讀 |
| `balcony_count` | `smallint` | — | 陽台數；網站未讀（房東房源使用 `wow.house_feature`） |
| `pet_allowed` | `boolean` | — | 可養寵物；設備篩選與卡片 |
| `cooking_allowed` | `boolean` | — | 可開伙；設備篩選與卡片 |
| `rental_period_months` | `smallint` | — | 最短租期（月）；網站未讀（詳情用 `listing.rental_period` 原文） |
| `upload_date` | `date` | — | 上架日期；網站以 `listing.upload_date` 為準 |

### 5.4 `lateterm.mrt_stations`（捷運站）

PK `id`；`UNIQUE (operator, station_key)`；GiST 索引
`idx_mrt_stations_location`。獨立參考資料，沒有對外關聯。

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `id` | `bigint`（identity, PK） | ✔ | 站點 ID |
| `operator` | `varchar(30)` | ✔ | 營運單位（如 `TRTC`） |
| `station_key` | `varchar(80)` | ✔ | 站點代碼（如 `BR01`）；`app.listing_transit.mrt_station_key` 對應 |
| `name_zh` | `varchar(80)` | ✔ | 站名；交通快取與詳情顯示 |
| `latitude` | `double precision` | ✔ | 緯度；`CHECK (-90..90)` |
| `longitude` | `double precision` | ✔ | 經度；`CHECK (-180..180)` |
| `location` | `geography(Point,4326)` | ✔（generated） | 由經緯度產生的 `geography`；GiST 索引 |
| `source` | `varchar(100)` | — | 資料來源 |
| `updated_at` | `timestamptz` | ✔ | 預設 `now()` |

寫入者：爬蟲／匯入腳本（本專案沒有寫入程式）。讀取者：
`backend/services/transit.py` 的 `refresh_transit()`，用來計算
`app.listing_transit`。

### 5.5 `lateterm.geocoding_cache`（地理編碼快取）

PK `id`；`UNIQUE (provider, query_address)`。同一組 provider＋地址只查一次，
重跑不會重複打 Nominatim。

| 欄位 | 型別 | 必填 | 說明／網站用途 |
|---|---|---|---|
| `id` | `bigint`（identity, PK） | ✔ | 快取 ID |
| `provider` | `varchar(30)` | ✔ | 目前為 `nominatim` |
| `query_address` | `text` | ✔ | 查詢字串；唯一鍵的一部分 |
| `latitude` | `double precision` | — | 命中緯度 |
| `longitude` | `double precision` | — | 命中經度 |
| `matched_address` | `text` | — | Nominatim 回傳的完整地址 |
| `precision` | `varchar(30)` | — | 精確度；網站腳本未使用 |
| `status` | `varchar(20)` | ✔ | `matched`／`not_found` |
| `created_at` | `timestamptz` | — | 預設 `now()` |
| `updated_at` | `timestamptz` | — | 預設 `now()` |

讀寫者：`scripts/sync_591.py` 的 `geocode` 與 `scripts/geocode_nimby.py`；
兩者都先查快取，沒有才呼叫 Nominatim 並插入。

### 5.6 `lateterm.processed_data`（舊版處理結果）

`UNIQUE (source, fk_source_listing_id)`；複合 FK
`(source, fk_source_listing_id)` → `source_listings (source, source_listing_id)`。
這是舊版 ETL 的處理結果，欄位與 `ml_listing_features` 高度重疊；目前 0 筆，
後端沒有查詢，但仍會隨同步腳本搬移。

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `source` | `text` | ✔ | 來源代碼 |
| `fk_source_listing_id` | `bigint` | ✔ | 591 原始房源 ID |
| `layout_type` | `varchar(20)` | — | 格局類型 |
| `bedrooms` / `living_rooms` / `bathrooms` | `smallint` | — | 房／廳／衛 |
| `rent` | `integer` | — | 租金 |
| `area_sqm` | `real` | — | 面積（平方公尺） |
| `rent_per_ping` | `real` | — | 每坪租金 |
| `floor_type` | `varchar(30)` | — | 樓層類型 |
| `current_floor_start` / `current_floor_end` / `total_floor` | `smallint` | — | 樓層欄位 |
| `floor_ratio` | `real` | — | 樓層比例 |
| `is_basement` / `is_rooftop_addition` / `is_whole_building` | `boolean` | — | 樓層旗標 |
| `district` | `varchar(20)` | — | 行政區 |
| `road` | `varchar(100)` | — | 路名 |
| `nearest_mrt_distance_m` / `nearest_bus_distance_m` | `integer` | — | 最近捷運／公車距離 |
| `has_mrt` | `boolean` | — | 是否有捷運 |
| `mrt_distance_bucket` | `varchar(20)` | — | 捷運距離分級 |
| `shopping_center_count` / `restaurant_count` | `smallint` | — | 商圈／餐廳數量 |
| `elementary_count` / `middle_school_count` / `college_count` | `smallint` | — | 學校數量 |
| `nearest_elementary_distance_m` / `nearest_middle_school_distance_m` / `nearest_college_distance_m` | `integer` | — | 最近學校距離 |
| `refrigerator` / `washing_machine` / `tv` / `air_conditioner` / `water_heater` | `boolean` | — | 設備旗標（舊命名） |
| `bed` / `wardrobe` / `cable` / `internet` / `gas` / `sofa` / `has_table` / `balcony` / `elevator` / `parking` | `boolean` | — | 設備旗標（舊命名） |
| `facility_score` / `balcony_count` | `smallint` | — | 設備分數／陽台數 |
| `pet` / `cook` | `boolean` | — | 寵物／開伙（舊命名） |
| `rental_period_months` | `smallint` | — | 最短租期 |
| `upload_date` | `date` | — | 上架日期 |
| `kind` | `smallint` | — | 房型代碼 |
| `allow_student` / `allow_worker` / `allow_family` | `boolean` | — | 可租身分 |

### 5.7 `house`（房源主體）

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `id` | `bigint`（identity, PK） | ✔ | 對外房源 ID |
| `source` | `text` | ✔ | 來源代碼，預設 `591` |
| `source_listing_id` | `bigint` | ✔ | 來源站台房源 ID |
| `is_active` | `boolean` | ✔ | 是否上架中，預設 `true` |
| `delisted_at` | `timestamptz` | — | 下架時間 |
| `title` | `text` | ✔ | 標題 |
| `kind` | `smallint`（FK → `house_kind.code`） | ✔ | 房源類別代碼 |
| `rent` | `integer` | ✔ | 月租（元），`CHECK (rent >= 0)` |
| `pattern_text` | `text` | ✔ | 格局文字（如「3房2廳2衛」） |
| `sqm_text` | `text` | ✔ | 坪數文字 |
| `floor_text` | `text` | ✔ | 樓層文字 |
| `full_address` | `text` | ✔ | 完整地址 |
| `pet_text` | `text` | ✔ | 寵物文字 |
| `cook_text` | `text` | ✔ | 開伙文字 |
| `rental_period` | `text` | ✔ | 租期 |
| `upload_text` | `text` | ✔ | 上架日期文字 |
| `identity_text` | `text` | — | 身分限制文字 |
| `description` | `text` | ✔ | 房源描述 |
| `upload_date` | `date` | ✔ | 上架日期（列表 `newest` 排序依據） |
| `source_url` | `text` | — | 來源頁面網址 |
| `latitude` / `longitude` | `double precision` | — | 座標 |
| `geocode_precision` | `text` | — | 地理編碼精確度 |
| `raw_crawled_at` | `timestamptz` | — | 來源爬取時間 |
| `synced_at` | `timestamptz` | ✔ | 最近一次同步時間，預設 `now()` |
| `created_at` / `updated_at` | `timestamptz` | ✔ | 稽核時間，預設 `now()` |

唯一鍵：`(source, source_listing_id)`。

### 5.8 `house_feature`（結構化特徵）

以 `house_id` 為主鍵並外鍵指向 `house`。欄位沿用 Postgres 扁平命名。

**核心（皆可空）**：`district`、`road`、`layout_type`、`bedrooms`、`living_rooms`、
`bathrooms`、`area_ping`、`rent_per_ping`、`allow_student`、`allow_worker`、
`allow_family`、`floor_type`、`current_floor_start`、`current_floor_end`、
`total_floor`、`floor_ratio`、`is_basement`、`is_rooftop_addition`、
`is_whole_building`、`has_mrt`、`mrt_distance_bucket`、`nearest_mrt_distance_m`、
`nearest_bus_distance_m`、`facility_score`、`balcony_count`、`pet_allowed`、
`cooking_allowed`、`rental_period_months`、`shopping_center_count`、
`restaurant_count`、`elementary_school_count`、`middle_school_count`、
`college_count`、`nearest_elementary_school_distance_m`、
`nearest_middle_school_distance_m`、`nearest_college_distance_m`。

**設備旗標（`boolean`）**：`has_refrigerator`、`has_washing_machine`、`has_tv`、
`has_air_conditioner`、`has_water_heater`、`has_bed`、`has_wardrobe`、
`has_cable`、`has_internet`、`has_gas`、`has_sofa`、`has_table`、`has_balcony`、
`has_elevator`、`has_parking`。

> `rent`／`kind`／`upload_date` **不重複存放**，一律以 `house` 為準。

索引：`idx_house_feature_district`、`idx_house_feature_mrt`。

### 5.9 `house_image`（圖片）

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `house_id` | `bigint`（PK, FK → `house`） | ✔ | 房源識別碼 |
| `sort_order` | `smallint`（PK） | ✔ | 圖片序號；`0` 為封面 |
| `url` | `text` | ✔ | 圖片 URL |
| `media_type` | `text` | ✔ | `photo`／`video_thumb`，預設 `photo` |
| `storage_key` | `text` | — | SeaweedFS 的物件 key；規則見 [`../design/storage.md`](../design/storage.md) §5 |

`storage_key` 由 `wow_site/scripts/backfill_storage_key.py` 回填（僅寫入 bucket 內確實
存在的物件），可重複執行。

### 5.10 `house_text`（分類文字）

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `house_id` | `bigint`（PK, FK → `house`） | ✔ | 房源識別碼 |
| `category` | `text`（PK） | ✔ | `transportation`／`activity`／`education` |
| `sort_order` | `smallint`（PK） | ✔ | 同分類內的排序 |
| `line_text` | `text` | ✔ | 文字內容 |

### 5.11 `house_facility`（設備標籤）

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `house_id` | `bigint`（PK, FK → `house`） | ✔ | 房源識別碼 |
| `source` | `text`（PK） | ✔ | `listing`（房東表單填寫的設備）／`vision`（影像偵測投影） |
| `sort_order` | `smallint`（PK） | ✔ | 同房源、同來源內的排序 |
| `tag` | `text` | ✔ | 設備標籤（供頁面顯示） |

兩個來源各自從 `sort_order = 0` 起算，頁面顯示時依 `(source, sort_order)` 排序
（`listing` 在前），同一標籤只顯示一次。索引 `ix_house_facility_source_tag`
（`source, tag, house_id`）供照片篩選的 `EXISTS` 查詢使用。

### 5.12 `house_stop`（鄰近站點）

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `house_id` | `bigint`（PK, FK → `house`） | ✔ | 房源識別碼 |
| `mode` | `text`（PK） | ✔ | 交通方式：`mrt`／`bus` |
| `sort_order` | `smallint`（PK） | ✔ | 由近到遠，`0` 為最近 |
| `name` | `text` | ✔ | 站點名稱 |
| `distance_m` | `integer` | ✔ | 距離（公尺） |

591 房源沒有寫入這張表，交通資訊改讀 `app.listing_transit`。房東房源由
`backend/services/transit.py` 的 `refresh_transit()` 寫入：捷運最多 3 筆
（`sort_order` 由近到遠），公車取最近 1 筆。

### 5.13 `house_kind`（房源類別字典）

| `code` | `name` |
|---|---|
| `1` | 整層住家 |
| `2` | 獨立套房 |
| `3` | 分租套房 |
| `4` | 雅房 |
| `8` | 車位 |
| `24` | 其他 |

> 代碼定義沿用 591 爬蟲（見 `591_webcrawler/`）。目前資料僅出現 `1`～`4`。

### 5.14 `mrt_station`（捷運站）

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `id` | `bigint`（identity, PK） | ✔ | 站點識別碼 |
| `operator` | `text` | ✔ | 營運單位（如 `TRTC`） |
| `station_key` | `text` | ✔ | 站點代碼（如 `BR01`） |
| `name_zh` | `text` | ✔ | 站名 |
| `latitude` / `longitude` | `double precision` | ✔ | 座標 |
| `location` | `geography(Point, 4326)` | — | PostGIS 點，GiST 索引 |
| `source` | `text` | — | 資料來源 |
| `updated_at` | `timestamptz` | ✔ | 預設 `now()` |

唯一鍵：`(operator, station_key)`。索引：`idx_mrt_station_location`（GiST）。

### 5.15 `detection_run`（偵測批次）

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `run_id` | `text`（PK） | ✔ | 例如 `yolo26m_c025`；同名即可續跑 |
| `model_id` | `text` | ✔ | catalog 的模型 ID（例如 `yolo26m`） |
| `weights` | `text` | ✔ | 權重檔名（相對於 `DETECTION_MODEL_DIR`） |
| `weights_sha256` | `text` | ✔ | 權重雜湊；續跑時用來確認模型沒被換掉 |
| `conf` | `double precision` | ✔ | 推論門檻（明細表保留的框），`0 < conf < 1` |
| `imgsz` | `smallint` | ✔ | 推論尺寸，預設 640 |
| `labels` | `jsonb` | ✔ | 模型類別清單（英文，來自 `model.names`） |
| `project_conf` | `jsonb` | — | 投影門檻 `{label: conf}`；空值代表用預設 |
| `created_at` | `timestamptz` | ✔ | 建立時間 |
| `finished_at` | `timestamptz` | — | 全部照片都處理完且投影後才寫入 |

### 5.16 `image_detection`（每張圖的偵測結果）

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `run_id` | `text`（PK, FK → `detection_run`） | ✔ | 所屬批次；刪除 run 會 cascade |
| `storage_key` | `text`（PK） | ✔ | SeaweedFS 物件 key，也是續跑的自然鍵 |
| `house_id` | `bigint` | ✔ | 冗餘欄位（不設外鍵），加速依房源查詢 |
| `sort_order` | `smallint` | ✔ | 對應 `house_image.sort_order` |
| `status` | `text` | ✔ | `done`／`failed` |
| `detections` | `jsonb` | ✔ | `[{label, conf, box:[x1,y1,x2,y2]}]`，原圖像素座標 |
| `width` / `height` | `integer` | — | 原圖尺寸 |
| `inference_ms` | `integer` | — | 該張圖的推論時間 |
| `attempts` | `smallint` | ✔ | 已處理次數；`--retry-failed` 以此判斷上限 |
| `error` | `text` | — | 失敗原因 |
| `updated_at` | `timestamptz` | ✔ | 最後寫入時間 |

刻意**不設** `house_image` 外鍵：`house_image` 可能被整個重建（先刪後插），若設了
`ON DELETE CASCADE`，重建一次就會清空十幾萬筆偵測結果。

### 5.17 `landlord_listing`（房東刊登）

`house_id` 同時是主鍵與 `house` 外鍵（`ON DELETE CASCADE`）；基本房源欄位仍放在
`house` 與其子表，這張表只存刊登狀態、費用、聯絡方式與人工確認。

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `house_id` | `bigint`（PK, FK → `house`） | ✔ | 對應的房源 |
| `owner_user_id` | `bigint`（FK → `users`） | ✔ | 刊登者 |
| `request_key` | `uuid` | ✔ | 前端冪等鍵；同一房東不可重複 |
| `status` | `text` | ✔ | `unpublished`／`published`／`withdrawn`，預設 `unpublished` |
| `analysis_status` | `text` | ✔ | `pending`／`done`／`failed`，預設 `pending` |
| `analysis_run_id` | `text`（FK → `detection_run`） | — | 最近一次影像分析批次；run 刪除時設 NULL |
| `confirmed_facilities` | `jsonb` | — | 人工確認的設備；NULL 表示未確認，空陣列表示確認不列任何設備 |
| `confirmation_snapshot` | `text` | — | 人工確認當下的證據快照（照片、偵測結果、門檻） |
| `deposit` | `integer` | ✔ | 押金，`>= 0` |
| `management_fee` | `integer` | ✔ | 管理費，`>= 0` |
| `rental_subsidy` | `boolean` | ✔ | 是否可申請租金補助 |
| `additional_notes` | `text` | ✔ | 補充說明，預設空字串 |
| `contact_name` | `text` | ✔ | 聯絡人 |
| `contact_phone` | `text` | ✔ | 聯絡電話 |
| `contact_role` | `text` | ✔ | `landlord`／`agent`，預設 `landlord` |
| `contact_hours` | `text` | ✔ | 可聯絡時段，預設空字串 |
| `environment_analysis` | `jsonb` | — | 裝潢與浴室等居住環境分析結果 |
| `created_at` / `updated_at` | `timestamptz` | ✔ | 稽核時間 |

限制與索引：

- `UNIQUE (owner_user_id, request_key)`（`uq_landlord_request`）。
- `CHECK status`、`CHECK analysis_status`、`CHECK contact_role`、`CHECK deposit/management_fee >= 0`。
- `ix_landlord_owner_updated`（`owner_user_id, updated_at`）、
  `ix_landlord_status_updated`（`status, updated_at`）。

> `review_status`（`unconfirmed`／`confirmed`／`stale`）是服務層依
> `confirmation_snapshot` 計算的唯讀狀態，**不是資料表欄位**。
>
> `environment_analysis` 刻意不加入 ORM 模型：migration 尚未執行的環境不能讓
> ORM 的 `INSERT/RETURNING` 依賴它。存取一律使用 `text()`，見
> [`../design/landlord.md`](../design/landlord.md) §5。

### 5.18 會員相關表格

#### `users`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `user_id` | `bigint`（identity always, PK） | ✔ | 會員編號 |
| `email` | `varchar(254)` | ✔ | 登入 Email；`lower(email)` 唯一 |
| `user_name` | `varchar(30)` | ✔ | 顯示名稱（API 的 `nickname`） |
| `is_landlord` | `boolean` | ✔ | 是否為房東身分，預設 `false` |
| `password_hash` | `text` | ✔ | Argon2id 密碼雜湊 |
| `password_algo` | `varchar(20)` | ✔ | 密碼演算法，預設 `argon2id` |
| `status` | `varchar(1)` | ✔ | `A` 正常／`I` 停用／`L` 鎖定，預設 `A` |
| `failed_attempts` | `integer` | ✔ | 連續登入失敗次數，`>= 0` |
| `locked_until` | `timestamptz` | — | 鎖定到期時間 |
| `email_verified_at` | `timestamptz` | — | Email 驗證完成時間 |
| `password_changed_at` | `timestamptz` | ✔ | 密碼最後變更時間 |
| `last_login_at` | `timestamptz` | — | 最後登入時間 |
| `created_at` / `updated_at` | `timestamptz` | ✔ | 稽核時間 |

#### `sessions`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `session_id` | `uuid`（PK） | ✔ | 登入紀錄編號 |
| `user_id` | `bigint`（FK → `users`，CASCADE） | ✔ | 所屬會員 |
| `token_hash` | `varchar(64)` | ✔ | token 的 SHA-256；唯一 |
| `user_agent` | `text` | — | 裝置資訊，僅供紀錄 |
| `created_at` | `timestamptz` | ✔ | 建立時間 |
| `expires_at` | `timestamptz` | ✔ | 到期時間 |
| `revoked_at` | `timestamptz` | — | 登出／撤銷時間；NULL 表示有效 |

索引：`sessions_user_id_idx`、`sessions_token_hash_idx`（唯一）。

#### `email_verifications`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `id` | `uuid`（PK） | ✔ | 驗證流程編號 |
| `email` | `varchar(254)` | ✔ | 被驗證的 Email；唯一 |
| `code_hash` | `varchar(64)` | ✔ | 驗證碼 HMAC |
| `flow_token_hash` | `varchar(64)` | ✔ | 瀏覽器流程憑證的雜湊 |
| `expires_at` | `timestamptz` | ✔ | 驗證碼到期時間 |
| `last_sent_at` | `timestamptz` | ✔ | 最後寄送時間（重寄冷卻） |
| `failed_attempts` | `integer` | ✔ | 驗證失敗次數 |
| `verified_at` | `timestamptz` | — | 驗證成功時間 |
| `consumed_at` | `timestamptz` | — | 註冊完成時間 |
| `created_at` | `timestamptz` | ✔ | 建立時間 |

#### `password_reset_tokens`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `token_id` | `uuid`（PK） | ✔ | 重設紀錄編號 |
| `user_id` | `bigint`（FK → `users`，CASCADE） | ✔ | 所屬會員 |
| `token_hash` | `varchar(64)` | ✔ | token 的 SHA-256；唯一 |
| `created_at` | `timestamptz` | ✔ | 建立時間 |
| `expires_at` | `timestamptz` | ✔ | 到期時間 |
| `used_at` | `timestamptz` | — | 使用時間；NULL 表示尚未使用 |

索引：`prt_user_id_idx`、`prt_token_hash_idx`（唯一）。

> 會員表的設計理由與端點見 [`../design/auth.md`](../design/auth.md) 與
> [`../api/wow-site-api.md`](../api/wow-site-api.md)。

### 5.19 收藏與助手對話

#### `favorite`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `user_id` | `bigint`（PK, FK → `users`，CASCADE） | ✔ | 會員 |
| `listing_id` | `bigint`（PK） | ✔ | 來源房源 ID，不設跨 schema 外鍵 |
| `created_at` | `timestamptz` | ✔ | 加入收藏時間 |

索引：`ix_favorite_user_created`（`user_id, created_at`）。

#### `conversation`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `id` | `integer`（identity, PK） | ✔ | 對話編號 |
| `user_id` | `bigint`（FK → `users`，CASCADE） | ✔ | 所屬會員 |
| `title` | `varchar(80)` | ✔ | 對話標題 |
| `context_ids` | `bigint[]` | ✔ | 助手最近一次搜尋的房源 ID，供「比較前兩間」等指令 |
| `created_at` / `updated_at` | `timestamptz` | ✔ | 稽核時間 |

索引：`ix_conversation_user_updated`（`user_id, updated_at`）。

#### `conversation_message`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `id` | `integer`（identity, PK） | ✔ | 訊息編號 |
| `conversation_id` | `integer`（FK → `conversation`，CASCADE） | ✔ | 所屬對話 |
| `role` | `varchar(16)` | ✔ | `user`／`assistant` 等角色 |
| `content` | `text` | ✔ | 文字內容 |
| `payload` | `jsonb` | — | 卡片、比較表與放寬建議 |
| `created_at` | `timestamptz` | ✔ | 建立時間 |

索引：`ix_conversation_message_conversation_id`。

> `conversation.context_ids` 與 `favorite.listing_id` 只存 id，原房源在
> `lateterm`／`wow.house`；同步來源資料時不會被外鍵擋住。

### 5.20 `promo_slide`（搜尋頁推廣輪播）

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `promo_id` | `bigint`（identity always, PK） | ✔ | 輪播編號 |
| `title` | `varchar(100)` | ✔ | 標題，同時作為圖片替代文字 |
| `description` | `varchar(200)` | — | 文字卡片說明；只填網址時可帶入對方網站的 `og:description` |
| `link_url` | `varchar(500)` | — | 點擊連結 |
| `storage_key` | `text` | — | 物件儲存 key（`promo/…`）；NULL 表示沒有圖片，前台顯示文字卡片 |
| `sort_order` | `integer` | ✔ | 輪播順序，預設 `0` |
| `enabled` | `boolean` | ✔ | 是否啟用，預設 `true` |
| `starts_at` / `ends_at` | `timestamptz` | — | 顯示期間；NULL 表示不限 |
| `created_at` / `updated_at` | `timestamptz` | ✔ | 稽核時間 |

限制：`ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at`
（`ck_promo_slide_period`）。

### 5.21 搜尋衍生資料

這 5 張表都由來源端批次產生，再透過 `scripts/sync_source_data.py` 整表覆蓋。
`listing_id` 對應 `lateterm.listing.id`，**不設外鍵**，避免來源同步被擋住。

#### `listing_renovation`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `listing_id` | `bigint`（PK） | ✔ | 來源房源 ID |
| `tier` | `text` | ✔ | `basic`／`standard`／`premium` |
| `p_basic` / `p_standard` / `p_premium` | `double precision` | ✔ | 三個等級的機率 |
| `model` | `text` | ✔ | 分類器（向量模型 + 內容雜湊） |
| `photos_fingerprint` | `text` | — | 推論照片的雜湊；房東換照片時據此重算 |
| `analyzed_at` | `timestamptz` | ✔ | 分析時間，預設 `now()` |

索引：`ix_listing_renovation_tier`。

#### `listing_photo_feature`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `listing_id` | `bigint`（PK） | ✔ | 來源房源 ID |
| `position` | `smallint`（PK） | ✔ | 照片序號，從 1 開始 |
| `label` | `text`（PK） | ✔ | 標籤；目前有 `dry_wet_separation`、`bathroom_checked` |
| `confidence` | `double precision` | ✔ | 標籤信心 |
| `model` | `text` | ✔ | 分類器 |
| `analyzed_at` | `timestamptz` | ✔ | 分析時間 |

索引：`ix_listing_photo_feature_label`（`label, listing_id`）。

#### `place`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `id` | `bigint`（PK） | ✔ | POI 編號 |
| `name` | `text` | ✔ | 名稱 |
| `brand` | `text` | — | 品牌 |
| `kind` | `text` | ✔ | OSM 的 `class:type`，例如 `shop:convenience` |
| `label` | `text` | ✔ | 中文類別別名 |
| `search_text` | `text` | ✔ | 名稱、品牌與別名合併後的搜尋字串 |
| `latitude` / `longitude` | `double precision` | ✔ | 座標 |
| `refreshed_at` | `timestamptz` | ✔ | 匯入時間 |

索引：`ix_place_search_text_trgm`（GIN trigram）、`pk_place`。
注意：trigram 需要三個字元以上；兩字關鍵字仍可能走 Seq Scan。

#### `nimby`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `id` | `text`（PK） | ✔ | 沿用前端 JSON 的 id |
| `category` | `text` | ✔ | 類別 |
| `name` | `text` | ✔ | 名稱 |
| `subtype` | `text` | ✔ | 子類型 |
| `address` | `text` | ✔ | 地址 |
| `latitude` / `longitude` | `double precision` | ✔ | 座標 |
| `location` | `geography(Point, 4326)` | — | PostGIS 點 |
| `refreshed_at` | `timestamptz` | ✔ | 載入時間 |

索引：`idx_nimby_location`（GiST）、`idx_nimby_category`。

#### `district_boundary`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `name` | `text`（PK） | ✔ | 行政區名稱 |
| `city` | `text` | ✔ | 縣市 |
| `geometry` | `geometry(MultiPolygon, 4326)` | ✔ | 邊界多邊形 |

索引：`idx_district_boundary_geometry`（GiST）。供助手以 `ST_Contains`
判斷 POI 落在哪一區。

### 5.22 管理後台

後台完整流程、角色與權限見 [`../design/admin.md`](../design/admin.md)。

#### `admin_users`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `admin_id` | `bigint`（identity always, PK） | ✔ | 管理員編號 |
| `email` | `varchar(254)` | ✔ | 登入 Email；`lower(email)` 唯一 |
| `display_name` | `varchar(50)` | ✔ | 顯示名稱 |
| `password_hash` | `text` | ✔ | Argon2id 密碼雜湊 |
| `password_algo` | `varchar(20)` | ✔ | 預設 `argon2id` |
| `role` | `varchar(20)` | ✔ | `super_admin`／`operator`／`reviewer` |
| `status` | `varchar(1)` | ✔ | `A`／`I`／`L`，預設 `A` |
| `failed_attempts` | `integer` | ✔ | 連續登入失敗次數，`>= 0` |
| `locked_until` | `timestamptz` | — | 鎖定到期時間 |
| `last_login_at` | `timestamptz` | — | 最後登入時間 |
| `password_changed_at` | `timestamptz` | ✔ | 密碼最後變更時間 |
| `must_change_password` | `boolean` | ✔ | 下次登入是否只能改密碼，預設 `true` |
| `password_expires_at` | `timestamptz` | — | 密碼到期時間 |
| `created_at` / `updated_at` | `timestamptz` | ✔ | 稽核時間 |

索引：`admin_users_email_lower_idx`（唯一，`lower(email)`）。

#### `admin_sessions`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `session_id` | `uuid`（PK） | ✔ | 登入紀錄編號 |
| `admin_id` | `bigint`（FK → `admin_users`，CASCADE） | ✔ | 管理員 |
| `token_hash` | `varchar(64)` | ✔ | token 的 SHA-256；唯一 |
| `ip` | `varchar(45)` | — | 登入 IP |
| `user_agent` | `text` | — | 裝置資訊 |
| `created_at` | `timestamptz` | ✔ | 建立時間 |
| `last_seen_at` | `timestamptz` | ✔ | 最後活動時間（閒置判斷） |
| `expires_at` | `timestamptz` | ✔ | 絕對到期時間 |
| `revoked_at` | `timestamptz` | — | 登出／撤銷時間 |

索引：`admin_sessions_admin_id_idx`、`admin_sessions_token_hash_idx`（唯一）。

#### `admin_audit_log`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `audit_id` | `bigint`（identity always, PK） | ✔ | 稽核紀錄編號 |
| `admin_id` | `bigint`（FK → `admin_users`，SET NULL） | — | 操作者；帳號刪除後保留紀錄 |
| `action` | `varchar(64)` | ✔ | 例如 `admin.login.success` |
| `target_type` | `varchar(32)` | — | 目標類型 |
| `target_id` | `varchar(64)` | — | 目標 ID |
| `detail` | `jsonb` | ✔ | 判斷問題所需的細節；不得含密碼或 token |
| `ip` | `varchar(45)` | — | 來源 IP |
| `created_at` | `timestamptz` | ✔ | 建立時間 |

索引：`admin_audit_log_created_at_idx`、`admin_audit_log_admin_id_idx`。

#### `admin_job`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `job_id` | `bigint`（identity always, PK） | ✔ | 執行編號 |
| `job_key` | `integer` | ✔ | 對應任務定義的 `job_key`（邏輯關聯，不設外鍵） |
| `status` | `varchar(16)` | ✔ | `pending`／`running`／`succeeded`／`failed`／`cancelled` |
| `runner` | `varchar(16)` | ✔ | `server`／`windows` |
| `params` | `jsonb` | ✔ | 排入時的參數快照 |
| `triggered_by_job_id` | `bigint`（FK → `admin_job`，SET NULL） | — | 由哪一筆任務接續觸發 |
| `chain_depth` | `integer` | ✔ | 接續鏈深度，預設 `0` |
| `requested_by` | `bigint`（FK → `admin_users`，SET NULL） | — | 手動觸發者 |
| `requested_at` | `timestamptz` | ✔ | 排入時間 |
| `started_at` / `finished_at` | `timestamptz` | — | 開始／結束時間 |
| `exit_code` | `integer` | — | 程序 exit code |
| `message` | `text` | — | 結果訊息 |
| `log_tail` | `text` | — | 日誌尾端 |
| `cancel_requested_at` | `timestamptz` | — | 取消請求時間 |
| `alert_sent_at` | `timestamptz` | — | 失敗通知寄送成功時間 |
| `alert_error` | `text` | — | 失敗通知錯誤 |
| `worker_id` | `text` | — | 執行 worker |

索引與限制：

- `admin_job_active_key_idx`：`job_key` 在 `status IN ('pending','running')`
  時唯一，避免同一任務重複排入。
- `admin_job_requested_at_idx`（`requested_at DESC`）。
- `admin_job_claim_idx`（`runner, status, job_id`，`WHERE status = 'pending'`）。

#### `admin_job_definition`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `job_key` | `integer`（PK，sequence 配發） | ✔ | 任務流水號，建立後不可改 |
| `script` | `text` | ✔ | 模組路徑，例如 `scripts.demo_job` |
| `params` | `jsonb` | ✔ | 參數值，欄位由腳本表頭決定 |
| `label` | `text` | ✔ | 任務名稱 |
| `description` | `text` | ✔ | 說明，預設空字串 |
| `runner` | `varchar(16)` | ✔ | `server`／`windows` |
| `estimated_seconds` | `integer` | ✔ | 預估秒數，`>= 0` |
| `timeout_seconds` | `integer` | ✔ | 逾時秒數，`>= 1` |
| `default_every_minutes` | `integer` | ✔ | 預設間隔，`1`～`1440` |
| `alert_cooldown_minutes` | `integer` | — | 失敗通知冷卻分鐘；NULL 表示跟隨全域 |
| `danger` | `boolean` | ✔ | 是否為危險任務 |
| `enabled` | `boolean` | ✔ | 是否啟用 |
| `created_by` / `updated_by` | `bigint`（FK → `admin_users`，SET NULL） | — | 建立／更新者 |
| `created_at` / `updated_at` | `timestamptz` | ✔ | 稽核時間 |

`job_key` 由 `wow.admin_job_definition_key_seq` 配發。

#### `admin_job_schedule`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `job_key` | `integer`（PK） | ✔ | 對應任務定義（不設外鍵） |
| `enabled` | `boolean` | ✔ | 是否啟用排程，預設 `false` |
| `kind` | `varchar(16)` | ✔ | `interval`／`calendar` |
| `every_minutes` | `integer` | — | `interval` 使用，`1`～`1440` |
| `recurrence` | `jsonb` | — | `calendar` 使用；月／日／時／分，空集合代表不限制 |
| `next_run_at` | `timestamptz` | — | 下次執行時間；啟用時不可為 NULL |
| `last_enqueued_at` | `timestamptz` | — | 上次排入時間 |
| `updated_by` | `bigint`（FK → `admin_users`，SET NULL） | — | 更新者 |
| `updated_at` | `timestamptz` | ✔ | 更新時間 |

限制：`kind`、`every_minutes` 範圍、`kind` 與欄位組合、啟用時必須有
`next_run_at`。索引 `admin_job_schedule_due_idx`（`next_run_at`，`WHERE enabled`）。

#### `admin_job_notification`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `job_key` | `integer`（PK, FK → `admin_job_definition`，CASCADE） | ✔ | 任務 |
| `email` | `text`（PK） | ✔ | 收件人，一律轉小寫 |
| `enabled` | `boolean` | ✔ | 是否啟用，預設 `true` |
| `created_by` | `bigint`（FK → `admin_users`，SET NULL） | — | 建立者 |
| `created_at` | `timestamptz` | ✔ | 建立時間 |

#### `admin_worker`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `worker_id` | `text`（PK） | ✔ | worker 識別碼 |
| `runner` | `varchar(16)` | ✔ | `server`／`windows` |
| `hostname` | `text` | ✔ | 主機名稱 |
| `pid` | `integer` | — | 程序 ID |
| `started_at` | `timestamptz` | ✔ | 啟動時間 |
| `last_seen_at` | `timestamptz` | ✔ | 最後心跳時間 |

#### `admin_job_edge`

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `from_key` | `integer`（PK, FK → `admin_job_definition`，CASCADE） | ✔ | 前置任務 |
| `to_key` | `integer`（PK, FK → `admin_job_definition`，CASCADE） | ✔ | 被觸發任務；唯一 |
| `condition` | `varchar(16)` | ✔ | `success`／`failure`／`always`，預設 `success` |
| `created_at` | `timestamptz` | ✔ | 建立時間 |

限制：`from_key <> to_key`；`to_key` 唯一，代表**每個任務最多一個前置**。
`from_key` 仍可觸發多個後續。

---

## 6. DDL 節錄

以下只列 `lateterm` 與 `wow` 的核心 DDL；完整欄位以
`wow_site/alembic/baseline/lateterm.sql` 與 `wow_site/alembic/versions/` 為準，
欄位說明見 §5。這樣可避免同一份結構在文件與 migration 各維護一次。

### 6.1 `lateterm` 核心 DDL

只列 6 張表的鍵、外鍵與代表性欄位；其餘欄位見 baseline。

```sql
-- 來源刊登狀態：上下架的中心
CREATE TABLE lateterm.source_listings (
  id                  bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  source              varchar(50) NOT NULL,
  source_listing_id   bigint NOT NULL,
  kind                integer,
  source_history_date date,
  first_seen_at       timestamptz NOT NULL,
  last_seen_at        timestamptz NOT NULL,
  is_active           boolean NOT NULL,
  delisted_at         timestamptz,
  missing_count       integer NOT NULL,
  CONSTRAINT uq_source_listing UNIQUE (source, source_listing_id)
);

-- 591 房源主體：id 是網站公開的 listing_id
CREATE TABLE lateterm.listing (
  id                   bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  source               text,
  fk_source_listing_id bigint NOT NULL,
  source_url           text NOT NULL,
  title                text,
  rent                 integer,
  kind                 integer,
  images               text[],
  upload_date          date,
  crawled_time         timestamptz,
  latitude             double precision,
  longitude            double precision,
  -- 其餘欄位（地址、費用、原文、地理編碼…）見 baseline
  CONSTRAINT uq_source_listing_id UNIQUE (source, fk_source_listing_id),
  CONSTRAINT fk_listing_source_listing
    FOREIGN KEY (source, fk_source_listing_id)
    REFERENCES lateterm.source_listings (source, source_listing_id)
);

-- 搜尋特徵：1:1 指向 source_listings.id，不是 listing.id
CREATE TABLE lateterm.ml_listing_features (
  id                 bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  source_listing_fk  bigint NOT NULL
                     REFERENCES lateterm.source_listings(id),
  layout_type        varchar(30),
  bedrooms           smallint,
  living_rooms       smallint,
  bathrooms          smallint,
  area_ping          double precision,
  district           varchar(30),
  nearest_mrt_distance_m integer,
  has_refrigerator   boolean,
  has_washing_machine boolean,
  -- 其餘特徵欄位見 baseline
  CONSTRAINT ml_listing_features_source_listing_fk_key
    UNIQUE (source_listing_fk)
);

-- 舊版處理結果：複合 FK，目前 0 筆
CREATE TABLE lateterm.processed_data (
  source               text NOT NULL,
  fk_source_listing_id bigint NOT NULL,
  district             varchar(20),
  rent                 integer,
  upload_date          date,
  -- 其餘欄位見 baseline
  CONSTRAINT uq_listing_id_processed_data
    UNIQUE (source, fk_source_listing_id),
  CONSTRAINT fk_listing_processed_data
    FOREIGN KEY (source, fk_source_listing_id)
    REFERENCES lateterm.source_listings (source, source_listing_id)
);

-- 捷運站：location 是 generated column
CREATE TABLE lateterm.mrt_stations (
  id          bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  operator    varchar(30) NOT NULL,
  station_key varchar(80) NOT NULL,
  name_zh     varchar(80) NOT NULL,
  latitude    double precision NOT NULL CHECK (latitude BETWEEN -90 AND 90),
  longitude   double precision NOT NULL CHECK (longitude BETWEEN -180 AND 180),
  location    lateterm.geography(Point,4326)
              GENERATED ALWAYS AS (
                lateterm.st_setsrid(
                  lateterm.st_makepoint(longitude, latitude), 4326
                )::lateterm.geography
              ) STORED,
  source      varchar(100),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_mrt_station_key UNIQUE (operator, station_key)
);
CREATE INDEX idx_mrt_stations_location
  ON lateterm.mrt_stations USING gist (location);

-- 地理編碼快取
CREATE TABLE lateterm.geocoding_cache (
  id              bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  provider        varchar(30) NOT NULL,
  query_address   text NOT NULL,
  latitude        double precision,
  longitude       double precision,
  matched_address text,
  "precision"     varchar(30),
  status          varchar(20) NOT NULL,
  created_at      timestamptz DEFAULT now(),
  updated_at      timestamptz DEFAULT now(),
  CONSTRAINT geocoding_cache_provider_query_address_key
    UNIQUE (provider, query_address)
);
```

`rentdezhun.listing_enrichments` 的 FK 也指向 `source_listings.id`：

```sql
ALTER TABLE rentdezhun.listing_enrichments
  ADD CONSTRAINT listing_enrichments_source_listing_id_fkey
  FOREIGN KEY (source_listing_id)
  REFERENCES lateterm.source_listings(id) ON DELETE RESTRICT;
```

### 6.2 `wow` 核心 DDL

```sql
CREATE SCHEMA IF NOT EXISTS wow;

-- 房源類別字典
CREATE TABLE wow.house_kind (
  code smallint PRIMARY KEY,
  name text NOT NULL
);
INSERT INTO wow.house_kind (code, name) VALUES
  (1, '整層住家'), (2, '獨立套房'), (3, '分租套房'),
  (4, '雅房'), (8, '車位'), (24, '其他')
ON CONFLICT (code) DO NOTHING;

-- 房源主體
CREATE TABLE wow.house (
  id                bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  source            text    NOT NULL DEFAULT '591',
  source_listing_id bigint  NOT NULL,
  is_active         boolean NOT NULL DEFAULT true,
  delisted_at       timestamptz,
  title             text     NOT NULL,
  kind              smallint NOT NULL REFERENCES wow.house_kind(code),
  rent              integer  NOT NULL CHECK (rent >= 0),
  pattern_text      text NOT NULL,
  sqm_text          text NOT NULL,
  floor_text        text NOT NULL,
  full_address      text NOT NULL,
  pet_text          text NOT NULL,
  cook_text         text NOT NULL,
  rental_period     text NOT NULL,
  upload_text       text NOT NULL,
  identity_text     text,
  description       text NOT NULL,
  upload_date       date NOT NULL,
  source_url        text,
  latitude          double precision,
  longitude         double precision,
  geocode_precision text,
  raw_crawled_at    timestamptz,
  synced_at         timestamptz NOT NULL DEFAULT now(),
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_house_source UNIQUE (source, source_listing_id)
);
CREATE INDEX idx_house_active_newest ON wow.house (upload_date DESC, id) WHERE is_active;
CREATE INDEX idx_house_active_rent   ON wow.house (rent, id)             WHERE is_active;
CREATE INDEX idx_house_kind          ON wow.house (kind);

-- 結構化特徵（1:1）
CREATE TABLE wow.house_feature (
  house_id      bigint PRIMARY KEY REFERENCES wow.house(id) ON DELETE CASCADE,
  district      text,
  road          text,
  layout_type   text,
  bedrooms      smallint,
  living_rooms  smallint,
  bathrooms     smallint,
  area_ping     real,
  rent_per_ping real,
  allow_student boolean,
  allow_worker  boolean,
  allow_family  boolean,
  floor_type    text,
  current_floor_start smallint,
  current_floor_end   smallint,
  total_floor         smallint,
  floor_ratio         real,
  is_basement           boolean,
  is_rooftop_addition   boolean,
  is_whole_building     boolean,
  has_mrt               boolean,
  mrt_distance_bucket   text,
  nearest_mrt_distance_m integer,
  nearest_bus_distance_m integer,
  has_refrigerator    boolean,
  has_washing_machine boolean,
  has_tv              boolean,
  has_air_conditioner boolean,
  has_water_heater    boolean,
  has_bed             boolean,
  has_wardrobe        boolean,
  has_cable           boolean,
  has_internet        boolean,
  has_gas             boolean,
  has_sofa            boolean,
  has_table           boolean,
  has_balcony         boolean,
  has_elevator        boolean,
  has_parking         boolean,
  balcony_count       smallint,
  facility_score      smallint,
  pet_allowed         boolean,
  cooking_allowed     boolean,
  rental_period_months smallint,
  shopping_center_count smallint,
  restaurant_count      smallint,
  elementary_school_count smallint,
  middle_school_count     smallint,
  college_count           smallint,
  nearest_elementary_school_distance_m integer,
  nearest_middle_school_distance_m     integer,
  nearest_college_distance_m           integer
);
CREATE INDEX idx_house_feature_district ON wow.house_feature (district);
CREATE INDEX idx_house_feature_mrt      ON wow.house_feature (mrt_distance_bucket);

-- 圖片
CREATE TABLE wow.house_image (
  house_id    bigint   NOT NULL REFERENCES wow.house(id) ON DELETE CASCADE,
  sort_order  smallint NOT NULL,
  url         text     NOT NULL,
  media_type  text     NOT NULL DEFAULT 'photo'
              CHECK (media_type IN ('photo', 'video_thumb')),
  storage_key text,
  PRIMARY KEY (house_id, sort_order)
);

-- 分類文字
CREATE TABLE wow.house_text (
  house_id   bigint   NOT NULL REFERENCES wow.house(id) ON DELETE CASCADE,
  category   text     NOT NULL,
  sort_order smallint NOT NULL,
  line_text  text     NOT NULL,
  PRIMARY KEY (house_id, category, sort_order)
);

-- 設備標籤
CREATE TABLE wow.house_facility (
  house_id   bigint   NOT NULL REFERENCES wow.house(id) ON DELETE CASCADE,
  source     text     NOT NULL DEFAULT 'listing'
             CHECK (source IN ('listing', 'vision')),
  sort_order smallint NOT NULL,
  tag        text     NOT NULL,
  PRIMARY KEY (house_id, source, sort_order)
);
CREATE INDEX ix_house_facility_source_tag
  ON wow.house_facility (source, tag, house_id);

-- 批次偵測：一次執行的參數
CREATE TABLE wow.detection_run (
  run_id          text PRIMARY KEY,
  model_id        text NOT NULL,
  weights         text NOT NULL,
  weights_sha256  text NOT NULL,
  conf            double precision NOT NULL CHECK (conf > 0 AND conf < 1),
  imgsz           smallint NOT NULL DEFAULT 640 CHECK (imgsz > 0),
  labels          jsonb NOT NULL,
  project_conf    jsonb,
  created_at      timestamptz NOT NULL DEFAULT now(),
  finished_at     timestamptz
);

-- 每張圖一列；刻意不設 house_image 外鍵（house_image 重建時才不會被清空）
CREATE TABLE wow.image_detection (
  run_id       text NOT NULL REFERENCES wow.detection_run(run_id) ON DELETE CASCADE,
  storage_key  text NOT NULL,
  house_id     bigint NOT NULL,
  sort_order   smallint NOT NULL,
  status       text NOT NULL DEFAULT 'done' CHECK (status IN ('done', 'failed')),
  detections   jsonb NOT NULL DEFAULT '[]'::jsonb,
  width        integer,
  height       integer,
  inference_ms integer,
  attempts     smallint NOT NULL DEFAULT 1,
  error        text,
  updated_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (run_id, storage_key)
);
CREATE INDEX ix_image_detection_run_house
  ON wow.image_detection (run_id, house_id);

-- 鄰近站點
CREATE TABLE wow.house_stop (
  house_id   bigint   NOT NULL REFERENCES wow.house(id) ON DELETE CASCADE,
  mode       text     NOT NULL,
  sort_order smallint NOT NULL,
  name       text     NOT NULL,
  distance_m integer  NOT NULL,
  PRIMARY KEY (house_id, mode, sort_order)
);

-- 捷運站（PostGIS）
CREATE TABLE wow.mrt_station (
  id          bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  operator    text NOT NULL,
  station_key text NOT NULL,
  name_zh     text NOT NULL,
  latitude    double precision NOT NULL,
  longitude   double precision NOT NULL,
  location    geography(Point, 4326),
  source      text,
  updated_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_mrt_station_key UNIQUE (operator, station_key)
);
CREATE INDEX idx_mrt_station_location ON wow.mrt_station USING gist (location);

-- 房東刊登
CREATE TABLE wow.landlord_listing (
  house_id             bigint PRIMARY KEY
                       REFERENCES wow.house(id) ON DELETE CASCADE,
  owner_user_id        bigint NOT NULL REFERENCES wow.users(user_id),
  request_key          uuid NOT NULL,
  status               text NOT NULL DEFAULT 'unpublished'
                       CHECK (status IN ('unpublished', 'published', 'withdrawn')),
  analysis_status      text NOT NULL DEFAULT 'pending'
                       CHECK (analysis_status IN ('pending', 'done', 'failed')),
  analysis_run_id      text REFERENCES wow.detection_run(run_id) ON DELETE SET NULL,
  confirmed_facilities jsonb,
  confirmation_snapshot text,
  deposit              integer NOT NULL CHECK (deposit >= 0),
  management_fee       integer NOT NULL CHECK (management_fee >= 0),
  rental_subsidy       boolean NOT NULL,
  additional_notes     text NOT NULL DEFAULT '',
  contact_name         text NOT NULL,
  contact_phone        text NOT NULL,
  contact_role         text NOT NULL DEFAULT 'landlord'
                       CHECK (contact_role IN ('landlord', 'agent')),
  contact_hours        text NOT NULL DEFAULT '',
  environment_analysis jsonb,
  created_at           timestamptz NOT NULL DEFAULT now(),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_landlord_request UNIQUE (owner_user_id, request_key)
);
CREATE INDEX ix_landlord_owner_updated
  ON wow.landlord_listing (owner_user_id, updated_at);
CREATE INDEX ix_landlord_status_updated
  ON wow.landlord_listing (status, updated_at);
```

---

## 7. 資料來源與寫入邊界

`wow.house` 系列的 591 ETL 管線（`scripts/etl_lateterm_to_wow.sql`）已於
2026-11-03 移除，正式資料庫的 `wow.house` 與其子表目前只剩房東房源
（`wow.landlord_listing` + `wow.house`）在使用。搜尋與房源列表改為直接讀
`lateterm`／`app`（見 §13）；影像偵測仍寫入 `wow.detection_run`、
`wow.image_detection` 與 `wow.house_facility`。房東房源的 `wow.house_stop`
由 `refresh_transit` 批次補上；591 房源不使用這張表。

`lateterm` 並非完全由外部寫入：`scripts/sync_591.py` 會寫
`source_listings`、`listing`、`ml_listing_features` 與 `geocoding_cache`；
`mrt_stations` 與 `processed_data` 仍由來源端批次產生。`wow.mrt_station`（網站
自己的參考表）與 `lateterm.mrt_stations`（來源表）是兩張不同的表，不要混用。

`house_kind`（6 筆）與 `mrt_station`（109 筆）為參考資料，保留未刪除。

若未來要重建 591 房源的匯入流程，需重新設計來源對應與子表同步；舊版的對應規則
已不在本文件維護。

---

## 8. 寫入來源一覽

| 資料群組 | 主要寫入者 | 觸發方式 | 是否隨來源同步 |
|---|---|---|---|
| `lateterm.source_listings` | `scripts.sync_591` | scan upsert、verify 上下架 | 是（來源狀態） |
| `lateterm.listing` | `scripts.sync_591` | import-new、scan 更新租金、images、geocode | 是（來源明細） |
| `lateterm.ml_listing_features` | `scripts.sync_591` | import-new 寫入 `ingest.convert()` 結果 | 是（來源特徵） |
| `lateterm.geocoding_cache` | `sync_591` geocode、`geocode_nimby` | 查詢 Nominatim 後快取 | 是（來源快取） |
| `lateterm.mrt_stations` | 爬蟲／匯入腳本 | 來源批次 | 是 |
| `lateterm.processed_data` | 來源批次 | 舊流程；目前 0 筆 | 是 |
| `house`／`house_feature`／`house_image`／`house_text`／`house_facility` | 房東刊登 service、影像投影 | 房東儲存、批次分析 | 否 |
| `house_stop` | `refresh_transit` | 批次計算房東房源最近捷運／公車 | 否 |
| `landlord_listing` | 房東刊登 service | 儲存、上架／下架、人工確認 | 否 |
| `detection_run`／`image_detection` | 偵測批次、房東照片分析 | 批次推論 | 否（結果留在本站） |
| `users`／`sessions`／`email_verifications`／`password_reset_tokens` | 會員 service | 註冊、登入、重設密碼 | 否 |
| `favorite`／`conversation`／`conversation_message` | 收藏與助手 service | 會員操作 | 否 |
| `promo_slide` | 後台推廣管理 | 管理員新增／編輯 | 否 |
| `listing_renovation`／`listing_photo_feature` | 分類批次腳本 | 來源端批次 | 是 |
| `place`／`nimby`／`district_boundary` | 圖資匯入腳本 | 來源端批次 | 是 |
| `admin_*`／`admin_worker` | 後台 service／worker | 管理員操作、worker 心跳 | 否 |

---

## 9. 存取模式（repositories）

`LandlordRepository` 只處理房東房源；偵測結果與圖片查詢在 `DetectionRepository`。
搜尋與房源列表由 `ListingRepository` 直接讀 `lateterm`／`app`（見 §13）：
`listing` → `source_listings` → `ml_listing_features`，特徵表的外鍵是
`source_listings.id`，不是 `listing.id`。

### 9.1 房源與偵測

| Repository | 主要方法 | 說明 |
|---|---|---|
| `LandlordRepository` | `owned_listings(owner_user_id)` | 房東自己的刊登列表（預載 `house`、`feature`、`images`） |
| | `owned_listing(owner_user_id, house_id)` | 取單一房東刊登，可加鎖 |
| | `owned_request(owner_user_id, request_key)` | 冪等儲存請求紀錄 |
| | `begin_landlord_save(...)` | 以 advisory lock 序列化同一房東的儲存 |
| | `new_landlord_listing(...)` | 建立 `house` + `landlord_listing` |
| | `update_landlord_fields(...)` | 更新房源與特徵欄位 |
| | `replace_landlord_images(...)` | 重建房東照片列 |
| | `clear_landlord_vision(row)` | 清除舊的影像偵測投影 |
| | `environment_data(house_id)` / `save_environment_data(house_id, data)` | 讀寫 `environment_analysis`（raw SQL） |
| | `locked_landlord_photos(house_id, keys)` | 鎖住房源並確認照片未被替換 |
| | `publish_landlord_listing(row)` / `withdraw_landlord_listing(row)` | 上架／下架 |
| `DetectionRepository` | `ensure_run(...)` | 建立或驗證可續跑的批次 |
| | `save_result(payload)` / `save_results(payloads)` | 寫入每張圖的偵測結果 |
| | `image_url(house_id, sort_order)` | 反查圖片 URL（單張即時偵測用） |
| | `landlord_detection_rows(row)` / `detection_records(...)` | 房東照片的偵測資料 |
| `ListingRepository` | `candidate_rows(...)` / `page_candidate_keys(...)` | 搜尋候選與資料庫分頁 |
| | `detail_row(...)` / `rows_for(...)` / `map_rows(...)` | 房源詳情與列表組裝 |
| | `renovation_map(...)` / `transit_map(...)` / `inference_for(...)` | 讀取衍生與推論資料 |
| | `landlord_rows(...)` | 房東房源列表 |

### 9.2 會員、互動與推廣

| Repository | 主要方法 | 說明 |
|---|---|---|
| `UserRepository` | `get_by_email`、`get_by_id`、`add` | 會員帳號 |
| `SessionRepository` | `add`、`get_active_by_token_hash`、`revoke_all_for_user` | 會員登入會話 |
| `EmailVerificationRepository` | `get_by_email`、`add` | 註冊驗證 |
| `PasswordResetRepository` | `add`、`get_by_token_hash` | 重設密碼 |
| `FavoriteRepository` | `listing_ids`、`exists`、`add`、`remove` | 收藏 |
| `ConversationRepository` | `create`、`list_for_user`、`messages`、`append`、`save_context` | 助手對話 |
| `PromoRepository` | `list_all`、`list_active`、`get`、`add`、`delete` | 推廣輪播 |
| `PlaceRepository` | `matching`、`matching_in_district`、`ids_in_district`、`replace_all` | POI 查詢與匯入 |
| `NimbyRepository` | `all` | 嫌惡設施圖層 |

### 9.3 管理後台

| Repository | 主要方法 | 說明 |
|---|---|---|
| `AdminUserRepository` | `get_by_email`、`get_by_id`、`list_all`、`add` | 管理員帳號 |
| `AdminSessionRepository` | `add`、`get_active_by_token_hash`、`revoke`、`revoke_others` | 後台登入 |
| `AdminAuditRepository` | `add`、`list_entries`、`count_entries` | 稽核紀錄 |
| `AdminJobRepository` | `enqueue`、`claim_pending`、`mark_finished`、`cancel`、`heartbeat` | 批次執行與 worker |
| `AdminJobDefinitionRepository` | `list_all`、`create`、`update`、`set_trigger` | 任務目錄與前置關係 |
| `AdminJobNotificationRepository` | `list_for_job`、`add`、`set_enabled`、`delete` | 失敗通知收件人 |
| `AdminDashboardRepository` | `listing_stats`、`quality`、`freshness`、`daily_*` | 儀表板即時統計 |

---

## 10. 資料庫角色（建議）

| 角色 | 權限 |
|---|---|
| 網站角色 | 讀 `lateterm`／`rentdezhun`／`app`（搜尋與助手用，唯讀），讀寫 `wow` |
| 後台 worker | 與網站角色相同；需要讀寫 `wow.admin_*`、`wow.admin_worker` |
| 591 同步（`sync_591`） | 讀寫 `lateterm.source_listings`／`listing`／`ml_listing_features`／`geocoding_cache` |
| 來源同步腳本 | 讀來源 schema、寫入同步清單中的 17 張表 |

課堂環境目前以單一 `student` 帳號操作，正式環境再拆分。

---

## 11. 會員相關表格摘要

會員資料由網站自身寫入：

| 表 | 內容 |
|---|---|
| `wow.users` | 帳號、Argon2id 密碼雜湊、狀態、失敗次數與鎖定時間、房東身分 |
| `wow.sessions` | 登入會話（只存 token 的 SHA-256） |
| `wow.email_verifications` | 註冊驗證碼（HMAC）與流程憑證、到期與嘗試次數 |
| `wow.password_reset_tokens` | 重設密碼 token（HMAC）與到期時間 |

完整欄位見 §5.18；設計理由見 [`../design/auth.md`](../design/auth.md)，
端點見 [`../api/wow-site-api.md`](../api/wow-site-api.md)。

---

## 12. 未納入本版

- **加值欄位表**（`rentdezhun.listing_enrichments`）：同步腳本會搬移，但網站
  目前沒有查詢使用。欄位包含租賃型態、性別限制、租金補助、戶籍、稅籍、
  管理費與車位費。
- **照片房間分類**（`app.image_rooms`）：會同步，但後端目前沒有查詢。
- **舊版處理結果**（`lateterm.processed_data`）：仍會同步，但目前 0 筆，後端
  沒有查詢；完整欄位見 §5.6。
- **地理編碼快取**（`lateterm.geocoding_cache`）：只由 `sync_591` 與
  `geocode_nimby` 讀寫，網站 API 不直接查；欄位見 §5.5。
- **591 公車站點**：不在 `wow.house_stop`，而是由 `app.listing_transit` 提供；
  `house_stop.mode = 'bus'` 只用於房東房源。

---

## 13. 搜尋功能（wow-take5 整合，v1.1.0）

搜尋頁與 AI 助手直接讀 `lateterm`／`app`，不經過 `wow.house`。原因：這兩個
schema 由爬蟲、`sync_591` 與推論流程持續產生，直接讀取才不會慢一拍。

### 13.1 資料來源與角色

591 房源的主資料源是 `lateterm` 與 `app`。`wow` 只負責會員、房東、互動、
後台，以及從來源批次產生的搜尋衍生資料；`rentdezhun` 目前只有同步，沒有查詢。

| schema | 擁有者 | 本專案的用法 |
|---|---|---|
| `lateterm` | 爬蟲專案＋`sync_591` | 網站唯讀；`listing`、`source_listings`、`ml_listing_features`、`mrt_stations`、`geocoding_cache`、`processed_data`（另有 PostGIS 的 `spatial_ref_sys`）。`sync_591` 會寫前三張與 `geocoding_cache` |
| `rentdezhun` | 爬蟲專案 | 唯讀；`listing_enrichments` 會被同步，但網站目前未查詢 |
| `app` | take5 的推論／交通批次 | 唯讀；`image_detections`、`image_rooms`、`listing_inference`、`listing_transit`、`bus_stops` |
| `wow` | 本專案 | 讀寫；房源、房東、會員、收藏、助手、推廣、搜尋衍生與後台 |

#### 13.1.1 主要查詢鏈

591 搜尋與詳情不是從 `wow.house` 開始，而是（ER 圖見 §3.1）：

```text
lateterm.listing l
  JOIN lateterm.source_listings s
    ON s.source_listing_id = l.fk_source_listing_id
  JOIN lateterm.ml_listing_features f
    ON f.source_listing_fk = s.id

l.id = 對外公開的 listing_id
  ├── app.image_detections.listing_id
  ├── app.listing_inference.listing_id
  ├── app.listing_transit.listing_id
  ├── wow.favorite.listing_id
  ├── wow.listing_renovation.listing_id
  ├── wow.listing_photo_feature.listing_id
  └── wow.conversation.context_ids[]
```

> DDL 的 FK 是 `(source, fk_source_listing_id)` →
> `(source, source_listing_id)`，但 `ListingRepository._join_features()` 目前只寫
> `s.source_listing_id = l.fk_source_listing_id`，沒有帶 `source`。目前所有資料
> 都是 `591`，所以結果正確；混入其他來源時要補上 `source`。

家具篩選與證據查詢會把兩個來源合併：

```text
app.image_detections（YOLO 家具偵測）
  UNION ALL
wow.listing_photo_feature（本站推估的照片特徵）
```

#### 13.1.2 ID 與外鍵方向

| 欄位 | 指向 | 用途 |
|---|---|---|
| `lateterm.listing.id` | 對外 `listing_id` | 收藏、比較、`app.*`、搜尋衍生表都用這個 |
| `lateterm.listing` 的 `(source, fk_source_listing_id)` | `lateterm.source_listings` 的 `(source, source_listing_id)` | 複合 FK；591 原始房源 ID 也是圖片路徑 `591/<id>/...` |
| `lateterm.source_listings.id` | 來源狀態表的內部 ID | `ml_listing_features.source_listing_fk` 與 `listing_enrichments.source_listing_id` 指向它 |
| `lateterm.source_listings.source_listing_id` | 591 原始房源 ID | 與 `listing.fk_source_listing_id` 對應 |
| `lateterm.processed_data` 的 `(source, fk_source_listing_id)` | `lateterm.source_listings` 的 `(source, source_listing_id)` | 舊版處理結果的複合 FK；目前 0 筆 |
| `rentdezhun.listing_enrichments.source_listing_id` | `lateterm.source_listings.id` | 真 FK，`ON DELETE RESTRICT`；網站未查詢 |
| `app.*.listing_id` | `lateterm.listing.id` | 影像推論、交通與照片特徵（邏輯關聯，無 FK） |
| `wow.listing_renovation.listing_id`／`wow.listing_photo_feature.listing_id` | `lateterm.listing.id` | 搜尋衍生資料（邏輯關聯，無 FK） |

> `ml_listing_features.source_listing_fk` 指向 `source_listings.id`，不是
> `listing.id`；這是搜尋 join 最容易寫錯的地方。`processed_data` 則是複合 FK
> 指向 `(source, source_listing_id)`。

#### 13.1.3 各表角色與使用狀態

| 資料表 | 角色 | 網站直接讀取 | 主要用途／備註 |
|---|---|---|---|
| `lateterm.source_listings` | 來源刊登狀態 | ✔ | `is_active` 決定是否進搜尋；`first_seen_at`／`last_seen_at`／`delisted_at` 供儀表板 |
| `lateterm.listing` | 591 房源主體 | ✔ | 搜尋、列表、詳情、地圖、比較的主表 |
| `lateterm.ml_listing_features` | 結構化特徵 | ✔ | 行政區、面積、房廳衛、設備旗標；學區與學校距離目前未讀 |
| `lateterm.mrt_stations` | 捷運站參考資料 | ✘ | 由 `refresh_transit` 批次讀取，結果寫入 `app.listing_transit` |
| `lateterm.geocoding_cache` | 地理編碼快取 | ✘ | `sync_591` 與 `geocode_nimby` 讀寫；網站 API 不查 |
| `lateterm.processed_data` | 舊版處理結果 | ✘ | 會同步，但目前 0 筆、後端沒有查詢 |
| `rentdezhun.listing_enrichments` | 租屋條件加值欄位 | ✘ | 會同步，但網站目前未使用；欄位含租賃型態、性別限制、補助、戶籍、稅籍與費用 |
| `app.image_detections` | 每張照片的物件偵測 | ✔ | 與 `wow.listing_photo_feature` 合併成家具篩選與證據 |
| `app.image_rooms` | 照片房間分類 | ✘ | 會同步，但後端目前沒有查詢 |
| `app.listing_inference` | 已推論完成的刊登 | ✔ | 家具篩選用 `EXISTS` 確認該房源有推論結果 |
| `app.listing_transit` | 最近捷運／公車 | ✔ | 卡片與詳情頁的交通資訊 |
| `app.bus_stops` | 公車站牌 | ✘ | 由 `refresh_transit` 批次使用，網站不直接查 |

`lateterm.spatial_ref_sys` 是 PostGIS 的系統表，不是業務資料。

- **直接查詢**：`listing`、`source_listings`、`ml_listing_features`、
  `app.image_detections`、`app.listing_inference`、`app.listing_transit`。
- **網站實際使用的 `lateterm` 欄位**：
  - `listing`：`id`、`title`、`rent`、`kind`、`images`、`source_url`、
    `full_address`、`latitude`、`longitude`、`geocode_source`、
    `geocode_precision`、`upload_date`、`crawled_time`、`description`、
    `rental_period`、`deposit`、`management_fee`、`water_fee`、
    `electricity_fee`、`rent_includes`、`service_fee`、`parking_fee`、
    `fk_source_listing_id`。
  - `source_listings`：`id`、`source_listing_id`、`is_active`、
    `first_seen_at`、`last_seen_at`、`delisted_at`；`missing_count` 由
    `sync_591` 使用。
  - `ml_listing_features`：`source_listing_fk`、`layout_type`、`bedrooms`、
    `living_rooms`、`bathrooms`、`area_ping`、`district`、
    `current_floor_start`、`total_floor`、`nearest_mrt_distance_m`、
    `nearest_bus_distance_m`、`has_*` 設備旗標、`cooking_allowed`、
    `pet_allowed`。
- **批次間接使用**：`mrt_stations`、`bus_stops` 只用來產生
  `app.listing_transit`；`geocoding_cache` 由 `sync_591` 與 `geocode_nimby`
  讀寫，網站 API 不直接查。
- **僅同步、目前未使用**：`rentdezhun.listing_enrichments`、`app.image_rooms`、
  `lateterm.processed_data`。這三張表不應被當成目前網站功能的資料依賴。
- 來源表之間有 4 條外部鍵，全部指向 `lateterm.source_listings`：
  `listing`、`processed_data`、`ml_listing_features`（都在 `lateterm`）與
  `rentdezhun.listing_enrichments`。同步時以單一 `TRUNCATE` 語句處理；清單外的
  表沒有引用這些表，因此不需要 `CASCADE`。
- 模型只對應程式用到的欄位，不補齊整張表；來源新增欄位不會讓查詢失敗。
- `wow.favorite.listing_id`、`conversation.context_ids`、`listing_renovation`／
  `listing_photo_feature.listing_id` 只存 id，不設跨 schema 外鍵。

### 13.2 同步方式

```bash
cd wow_site
uv run python -m scripts.sync_source_data --source-env <DEV 的 env> --dump-only  # 先看筆數
uv run python -m scripts.sync_source_data --source-env <DEV 的 env>              # 覆蓋目標 DB
```

也可以從後台「批次任務 → 來源資料同步（DEV → PROD）」執行，參數與排程設定見
[`../design/admin.md`](../design/admin.md)。

DB 載入並比對筆數通過後，同一支腳本會把來源 SeaweedFS 的房源圖片增量複製到
本機（只新增與覆蓋，不刪除）。來源端點讀來源 `.env` 的 `S3_ENDPOINT`
（目前是 `http://localhost:8333`），目標讀本機 `.env`；`S3_BUCKET` 預設
`rental-images`。沒有 `S3_ENDPOINT` 會直接中止——資料庫有圖、檔案卻沒有，站台
就是一片 404，所以這裡不做隱性猜測。

```bash
# 完整跑一遍但完全不寫入（DB 與圖片都不動），上線前驗證用
uv run python -m scripts.sync_source_data --dry-run
```

- 同步 17 張表（12 張來源表 + 5 張 `wow` 衍生表），清單是
  `scripts/sync_source_data.py` 的 `SYNC_TABLES`。`tests/test_sync_source_data.py`
  會檢查來源表與 baseline 完全一致，避免漏同步或同步到不存在的表。
- 12 張來源表是：
  - `lateterm` 6 張：`source_listings`、`listing`、`ml_listing_features`、
    `mrt_stations`、`geocoding_cache`、`processed_data`。
  - `app` 5 張：`image_detections`、`image_rooms`、`listing_inference`、
    `listing_transit`、`bus_stops`。
  - `rentdezhun` 1 張：`listing_enrichments`。
- 5 張 `wow` 衍生表是：`listing_renovation`、`listing_photo_feature`、`place`、
  `nimby`、`district_boundary`。
- `wow.listing_detection` 與 `wow.listing_bigram` 不在同步清單內，而是載入後由同一筆交易重建
  （`app.image_detections` + `wow.listing_photo_feature` 合併成每筆 listing
  每個標籤一列，`confidence` 取最大值）。搜尋的偏好命中、必填家具與排名都查
  這張表，不必每次掃 48 萬列照片層級資料再即時去重。
- 作法是「`TRUNCATE` 整表 → `COPY` 新資料」，**不動 DDL**。索引、grant、統計
  與查詢計畫都保留（舊的 `pg_dump --clean` 會連 `wow.place` 的 trigram 索引一起
  刪掉）。結構變更仍走 alembic；欄位不一致時 COPY 會失敗並整批回滾。
- `TRUNCATE` 會取 `ACCESS EXCLUSIVE` 鎖，整個交易期間（數十秒）網站無法讀取
  這些表，請在低流量時段執行。
- 匯出前後都會驗證：來源缺表、dump 少表、目標缺表都會中止，不會先清空目標。
  目標預設會先備份這 17 張表到 `~/backups/wow_presync_<時間>.dump`
  （`--no-backup` 可關）。
- 不搬會員相關表（`wow.users`、`sessions`、`conversation` 等）與後台表。
- 來源端必須先跑完 `classify_renovation.py`、`classify_bathroom.py`、
  `import_places.py`、`load_nimby.py`、`import_district_boundaries.py`，
  否則目標的衍生資料會退版。
- 伺服器上的排程包裝是 `/home/student/.local/bin/wow-sync-source.sh`（crontab
  目前註解掉）；它會先用 `pg_dump` 做整庫備份，再呼叫這支腳本。

### 13.3 網站自行維護與同步的 `wow` 資料表

| 群組 | 資料表 | 說明 |
|---|---|---|
| 會員 | `users`、`sessions`、`email_verifications`、`password_reset_tokens` | 見 §5.18 |
| 互動 | `favorite`、`conversation`、`conversation_message` | 見 §5.19 |
| 房東 | `landlord_listing` | 見 §5.17 |
| 推廣 | `promo_slide` | 見 §5.20；`storage_key` 為 NULL 時顯示文字卡片 |
| 搜尋衍生 | `listing_renovation`、`listing_photo_feature`、`place`、`nimby`、`district_boundary` | 見 §5.21，隨同步覆蓋 |
| 後台 | `admin_users`、`admin_sessions`、`admin_audit_log`、`admin_job`、`admin_job_definition`、`admin_job_schedule`、`admin_job_notification`、`admin_worker`、`admin_job_edge` | 見 §5.22，不隨來源同步 |

### 13.4 Alembic 範圍

`wow_site/alembic` 是唯一的 alembic 環境，版本表 `wow.alembic_version`，目前
head 為 `20261106_03`。

- **`wow`**：由 `backend/models/` 的模型對應，可用 autogenerate。
  `alembic/env.py` 同時設定 `include_name`（資料庫側）與 `include_object`（模型側），
  兩者都只比對 `wow` schema——否則 autogenerate 會把來源表當成「缺表」而產生
  `CREATE TABLE lateterm.listing`。
- **`lateterm`／`app`／`rentdezhun`**：來源 schema，結構由 baseline 固定：

  | migration | 內容 |
  |---|---|
  | `20260929_01` | `lateterm`（6 張表；`mrt_stations.location` 是 generated `geography`，需要 `postgis` 在 `lateterm`） |
  | `20260929_02` | `app`（5 張表） |
  | `20260929_03` | `rentdezhun.listing_enrichments` |
  | `20261105_02` | 把上述分支與 `wow` 鏈合併 |
  | `20261105_03` | 移除舊的 `lateterm.alembic_version` |

  Baseline 採「守衛式」：對應的表已存在就 `return`，所以對 PROD／DEV 是 no-op；
  只有空資料庫才會真的建表。DDL 放在 `alembic/baseline/*.sql`，由 PROD 的
  `pg_dump` 產生，**之後的變更一律手寫 migration**，不要開 autogenerate
  （來源模型不完整，會產生假的 drop）。

- **近期 `wow` migration**：`20261105_01` 建立 `pg_trgm` 與
  `ix_place_search_text_trgm`；`20261105_04` 建立 `promo_slide`；
  `20261105_05` 讓 `storage_key` 可為 NULL 並新增 `description`。其餘
  `wow` migration 見 `wow_site/alembic/versions/`。

- **近期 `wow` migration**：`20261106_02` 建立 `wow.listing_detection`
  （去重後的偵測標籤）；`20261106_03` 建立 `wow.listing_bigram`
  （關鍵字查詢用的 bigram 索引）。兩者都會回填既有資料，之後由同步腳本重建。
- **近期來源 schema migration**：`20261106_01` 在 `lateterm.listing` 建立
  `ix_listing_default_sort`（見 §5.1）。來源表雖然不交給 autogenerate，
  索引仍由 alembic 管理，同步流程的 `TRUNCATE` 不會刪掉它。

`lateterm.mrt_stations.location`、`wow.mrt_station.location`、
`wow.nimby.location`、`wow.district_boundary.geometry` 的 PostGIS 型別會讓
`alembic check` 出現「Couldn't determine database type」警告，這是既有問題，
不影響比對結果。

---

## 附錄 A：與舊版 SQLite `house_*` 的差異

舊版 `wow_site` 後端以 SQLite（`data/house.db`）為資料庫，資料表為
`house_raw`／`house_processed`／`house_raw_image`／`house_raw_text`／
`house_raw_facility`／`house_processed_stop`。本版改為上述 Postgres 結構，
主要差異：

| 舊（SQLite） | 新（Postgres `wow`） | 差異 |
|---|---|---|
| `house_raw` | `house` | 主鍵改 `bigint` identity；加入 `source`／`source_listing_id`／上下架／稽核欄位 |
| `house_processed` | `house_feature` | 欄位改名為 Postgres 扁平命名；移除重複的 `rent`／`kind`／`upload_date` |
| `house_raw_image` | `house_image` | 加入 `media_type`／`storage_key` |
| `house_raw_text`（`category`） | `house_text` | 相同 |
| `house_raw_facility` | `house_facility` | 相同，新增 `source` 區分刊登與影像 |
| `house_processed_stop` | `house_stop` | 591 改由 `app.listing_transit` 提供；`house_stop` 由 `refresh_transit` 寫入房東房源 |
| — | `house_kind` | 新增類別字典 |
| — | `mrt_station` | 新增（PostGIS） |
| — | 會員／互動／房東／推廣／衍生／後台 | 本版新增 |

旗標欄位由 `SmallInteger`（0／1）改為 `boolean`；`crawled_time` 由 `Date`
改為 `timestamptz` 並更名 `raw_crawled_at`。

> 591 房源現在直接留在 `lateterm.listing`，不再複製到 `wow.house`；因此
> `lateterm.listing.id` 與 `wow.house.id` **沒有對應關係**（`wow.house` 只給
> 房東房源）。`backend/models/source.py` 舊註解寫「id 與 wow.house.id 相同」
> 是 ETL 時期的說法，已不適用。
