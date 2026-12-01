# 房東自刊（landlord）

會員自行上架房源、上傳照片、確認設備。功能預設關閉：`LANDLORD_ENABLED=false`
時，所有請求在最前面就回 503，不會有任何資料讀寫。

相關程式：

| 路徑 | 內容 |
|---|---|
| `backend/routers/landlord.py` | HTTP 介面；`to_http_error()` 統一轉換錯誤 |
| `backend/services/landlord_service.py` | 刊登流程、狀態、設備確認（交易邊界） |
| `backend/services/landlord_photo_service.py` | 照片內容驗證、安全審核、物件儲存、失敗清理 |
| `backend/services/landlord_photo_pipeline.py` | 儲存成功後，家具／裝潢／浴室的執行順序 |
| `backend/services/landlord_detection_service.py` | 家具辨識核心（可獨立程序執行） |
| `backend/services/landlord_environment_service.py` | 裝潢與浴室的單階段認領／執行／保存 |
| `backend/services/landlord_nsfw_service.py` | 任何照片寫入前的整批安全審核 |
| `backend/landlord/` | 領域規則：錯誤、證據快照、run 完整性、`inferred` |
| `backend/repositories/landlord_repository.py` | 房東房源、`environment_analysis`、列鎖 |
| `backend/repositories/detection_repository.py` | 偵測 run／結果與圖片查詢 |
| `scripts/landlord_detection_worker.py` | 房東辨識的獨立程序入口 |
| `scripts/landlord_environment_worker.py` | 裝潢／浴室分類器的獨立程序入口 |
| `scripts/landlord_nsfw_worker.py` | OpenNSFW2 的載入／分類（不 import `backend`；供單次執行與常駐程序重用） |
| `scripts/nsfw_daemon.py` | 常駐審核程序：模型只載入一次，透過 Unix socket 服務 |

## 1. 分層

```
router → service → repository → model
           │
           └─ detection/（模型、解碼、結果序列化，不碰 DB）
```

- service 不直接查資料表，也不把 session 交給其他 service。
- repository 之間不互相注入；需要影像證據時，由 `deps.py` 分別注入
  `LandlordRepository` 與 `DetectionRepository`。
- `backend/` 不匯入 `scripts/`；子程序入口一律放 `scripts/`。
- 寫入方法以 `@Transactional()` 標記交易邊界（commit／rollback 由裝飾器負責）；
  `save()` 的外層只負責失敗後的檔案清理，不自行提交。
- log 一律用 `structlog.get_logger("landlord…")`，由 `backend/config/logging.py`
  的 `configure_logging()` 統一格式；不用 `logging.getLogger`。

## 2. 一次儲存的流程

1. `require_landlord_enabled()`；停用時不做任何查詢。
2. `begin_landlord_save()`：以 advisory lock 序列化同一房東的儲存請求。
3. 編輯時先驗證所屬與 `If-Match` 版本，未授權的圖片不會進物件儲存。
4. `LandlordPhotoService.validate()`：張數、總大小、實際圖片內容。
5. `review()`：所有新圖整批送 NSFW 審核，**通過後才建立房源或寫入檔案**。
6. `store()`：逐張寫入 SeaweedFS（`landlord/{house_id}/{uuid}.{ext}`）；
   失敗時只清理本次新寫入的 key。
7. 更新房源欄位、重建照片列、必要時清除舊的影像證據。
8. `@Transactional()` 提交後回傳 `SaveResult(house_id, detail, detection_snapshot)`；
   router 依 `detection_snapshot` 決定是否排背景分析。
   commit 失敗時保留本次上傳的檔案（DB 可能已提交），其他失敗才清理。

照片內容（key 集合）有變動時，`analysis_status` 重設為 `pending`、
`analysis_run_id` 清空；只改文字或排序不會重跑模型。

## 3. 背景分析

`landlord_photo_pipeline.analyze_landlord_listing()`：

```
儲存成功 ──┬─ 裝潢等級（6 張平均取樣）──┐
           │                            ├─ 結果各自寫入 environment_analysis
           └─ 家具辨識（YOLO26m）──→ 浴室候選
```

- 家具辨識走 `get_registry()` → `UltralyticsDetector`，不直接 new 後端。
- 浴室必須等家具辨識完成，才有 `toilet` / `bathtub` 候選與門檻。
- 兩個工作互不取消；單一失敗只影響自己的欄位。

### 四個模型

| 階段 | 模型 | 執行方式 |
|---|---|---|
| 照片安全審核 | OpenNSFW2（Keras/TF） | 常駐 Python 3.11 子程序（Unix socket），CPU |
| 家具辨識 | YOLO26 Medium | registry；可用 `LANDLORD_DETECTION_PYTHON` 隔離 |
| 裝潢等級 | `<backbone> + joblib` | 獨立 VLM 子程序 |
| 浴室乾濕分離 | `<backbone> + joblib` | 同上 |

裝潢與浴室的 backbone 可能是 `siglip2-base`、`siglip2-so400m`、
`dinov2-large` 或其組合（目前上線為 `siglip2-base+dinov2-large`），由 joblib
bundle 的 `backbone` 欄位決定。

### 常駐審核程序

NSFW 的啟動成本幾乎都在 TensorFlow 初始化（約 3.4 秒），而且與圖片數量無關；
每次上傳都重新載入並不合算。審核因此改成常駐程序：`scripts/nsfw_daemon.py`
啟動時載入一次權重，之後以 Unix socket 接受批次圖檔路徑，單次審核約 0.1 秒。

- socket：`LANDLORD_NSFW_SOCKET`（預設 `data/run/nsfw.sock`，權限 `0600`）
- 第一次需要時由 API 自動拉起；uvicorn 啟動時也會在背景暖機，避免第一位
  使用者吃到冷啟動（`LANDLORD_NSFW_START_TIMEOUT_SECONDS`，預設 30 秒）
- 停止：`python -m scripts.nsfw_daemon --stop`
- 紀錄：`logs/nsfw-daemon.log`
- 常駐程序不在、逾時或回應無效時維持 fail closed：本批上傳回 503

## 4. 狀態欄位

| 欄位 | 值 | 意義 |
|---|---|---|
| `analysis_status` | `pending` / `done` / `failed` | 目前照片的影像辨識進度 |
| `review_status`（唯讀） | `unconfirmed` / `confirmed` / `stale` | 人工設備確認是否仍對應同一份證據 |
| `status` | `unpublished` / `published` / `withdrawn` | 刊登狀態；**語意待確認**（見 §7） |

`review_status` 的比較基準是 `equipment_evidence_snapshot()`：照片 key 集合、
房東自填設施、`analysis_status`、`run_id`、每張圖的狀態與偵測結果、投影門檻。
換封面不改變快照；新增或刪除照片、變更設施或換 run 會讓確認變成 `stale`。

## 5. `environment_analysis`

裝潢與浴室的結果以 JSONB 存在 `wow.landlord_listing.environment_analysis`。
存取刻意使用 `text()`（`LandlordRepository.environment_data()` /
`save_environment_data()`），**ORM model 不新增這個欄位**：migration 尚未執行
的環境，不能讓 ORM 的 INSERT/RETURNING 依賴它。

內容以大頭像（`fingerprint`）辨識照片批次；照片一換，舊結果就自動失效。

## 6. 驗證與限制

- 每張 ≤ 5 MB、最多 20 張、總計 ≤ 30 MB；JPEG／PNG／WebP，且必須是有效、
  非動畫、≤ 2,000 萬畫素的圖片。
- 裝置圖片會做 EXIF 轉正再推論，避免框位偏移。
- 家具辨識只採信「目前照片全部完成」的同一批 run；舊房源若同時存在多個
  完整批次，不會任選一個。

## 7. 待確認

`status` 的三個值目前只是列舉，尚未定義：

- `published` 是否等於「已上架且可被搜尋」？
- 房東送出後是否要進待審核？誰核准／退回？
- 核准是否會新增狀態值（需要 migration）？

在問答確定前，公開搜尋只認 `status = 'published'` 且 `house.is_active = true`
的房源。

## 8. 測試

```bash
cd wow_site
.venv/bin/python -m pytest tests/test_landlord*.py -q
```

`test_landlord.py`（流程與 API）、`test_landlord_public.py`（搜尋／詳情契約）、
`test_landlord_evidence.py`（證據規則）、`test_landlord_detection.py`（背景辨識）、
`test_landlord_environment.py`（裝潢／浴室）、`test_landlord_nsfw.py`（審核）。
測試只使用記憶體物件與替身，不連資料庫、SeaweedFS 或載入模型。
