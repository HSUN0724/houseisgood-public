# 影像偵測（批次）

以訓練好的 YOLO 權重偵測全庫房源照片的物件，結果落到 `wow.image_detection`，
再投影成 `wow.house_facility`（`source = 'vision'`）供頁面顯示。

相關程式：

| 路徑 | 內容 |
|---|---|
| `backend/detection/` | 模型目錄、registry（延遲載入、LRU、全域鎖）、後端 |
| `backend/detection/labels/house_zh.py` | 18 類英中對照 |
| `backend/detection/mapping.py` | 門檻與聚合規則（純函式） |
| `backend/detection/images.py` | SeaweedFS／位元組 → EXIF 轉正後的 BGR ndarray |
| `backend/detection/results.py` | `detections` JSON 序列化與權重指紋 |
| `backend/detection/photo_selection.py` | 平均挑照片與浴室候選門檻 |
| `backend/repositories/detection_repository.py` | run 驗證、結果 UPSERT、圖片查詢 |
| `backend/services/facility_projection.py` | 明細 → `house_facility` 的投影 |
| `backend/services/landlord_detection_service.py` | 房東單一房源的背景辨識 |
| `backend/services/landlord_photo_pipeline.py` | 房東家具／裝潢／浴室的協調 |
| `scripts/detect_house_images.py` | `wow.house_image` 批次推論（目前即房東房源） |
| `scripts/landlord_detection_worker.py` | 房東辨識的獨立程序入口（stdin JSON） |
| `scripts/infer.py` | 591 房源批次推論（寫 `app.image_detections`；`sync_591 all` 會自動呼叫） |
| `scripts/detection_review.py` | 人工抽查與建議門檻 |

---

## 1. 資料規模

| 項目 | 數量 |
|---|---|
| `house_image`（`media_type = 'photo'`） | 113,534 張 |
| 有照片的房源 | 10,385 間（平均 10.9 張、最多 20 張） |
| SeaweedFS 物件 | 113,605 個、20.45 GB（平均 176 KB） |
| `house_facility`（`listing`） | 97,136 列、28 種標籤 |

只有 `media_type = 'photo'` 參與偵測；`video_thumb`（YouTube 縮圖）略過。

---

## 2. 模型與類別

`data/models/yolo26m_best.pt`（44 MB，ultralytics `8.4.174` 訓練，imgsz 640、
200 epochs、batch 8）內建 **18 類**：

```
air conditioner  冷氣      bathtub        浴缸      bed              床
chair            椅子      exhaust fan    排風扇    microwave        微波爐
mirror           鏡子      range hood     抽油煙機  refrigerator     冰箱
sink             水槽      sofa           沙發      stove            瓦斯爐
table            桌子      television     電視      toilet           馬桶
wardrobe         衣櫃      washing machine 洗衣機    window           窗戶
```

類別清單以 `model.names` 為準；批次腳本啟動時會比對 `house_zh.py`，有未對照的
類別就中止，避免結果被悄悄丟掉。`chair` 的訓練樣本極少（Label Studio 只有 3 個
草稿標註）；所有類別的投影門檻一律 0.4（未經抽查的初值）。

catalog 中的 `yolo26m` 指向 `yolo26m_best.pt`；`DETECTION_DEFAULT_MODEL` 可填
模型 ID 或權重檔名（`registry.resolve_spec` 兩者都接受）。

---

## 3. 三層資料模型

```
wow.detection_run        一次執行的參數（模型、SHA256、門檻）
        │ 1:N
        ▼
wow.image_detection      每張圖一列（status + 完整框）  ← 續跑檢查點
        │ 投影（可重入）
        ▼
wow.house_facility       每房一列一個標籤（source = 'listing' | 'vision'）
```

### 為什麼不直接寫 `house_facility`

| 問題 | 直接寫會怎樣 |
|---|---|
| 粒度 | `house_facility` 是每房彙總，無法知道 10 張圖跑到第幾張 |
| 續跑 | 中途失敗後，半套結果與「跑完但標籤少」無法區分 |
| 重跑 | 換模型或調門檻就得先刪再跑；舊結果無法比較 |
| 稽核 | 不知道標籤來自哪張圖、哪個模型、信心多少 |

明細表就是正式的偵測結果；`house_facility` 只是投影，隨時可重建。

### `image_detection` 不設 `house_image` 外鍵

`house_image` 可能被整個重建（先刪後插）。若明細表設了 `ON DELETE CASCADE`，
重建一次就會清空十幾萬筆結果。

因此改以 `storage_key` 當自然鍵：

* key 沒變的圖片，偵測結果自然保留。
* 圖片被換掉的房源，key 對不上，需補跑並重新投影。

---

## 4. 續跑

工作單位是一張圖，主鍵 `(run_id, storage_key)`，因此重跑冪等。

1. **認領**：撈出「這個 run 還沒有 `done` 紀錄」的照片，`LIMIT batch`。
2. **讀圖**：從 SeaweedFS 取 bytes → PIL 解碼 → `exif_transpose` 轉正 → BGR ndarray。
   同批以執行緒池並行下載（最多 8 條）。
3. **推論**：整批送進 ultralytics；失敗時退回逐張，單張壞檔只記該張 `failed`。
4. **寫回**：整批 upsert，一次 commit。`attempts` 每次 +1。
5. **中斷**：`Ctrl-C` 會跑完當前批；`kill -9` 最多損失一批。重下同一條指令即續跑。
6. **失敗重試**：預設跳過 `failed`；`--retry-failed` 只重試 `attempts < 3` 的。
7. **併發**：同一台機器用 `pg_try_advisory_lock` 互斥，第二個程序直接退出。

`finished_at` 只在**全部照片**都處理完後才寫入。

---

## 5. 門檻：兩層

| 階段 | 門檻 | 原因 |
|---|---|---|
| 推論（寫明細） | `0.25` | 低門檻把框全留下；之後調門檻只需重跑投影（數秒），不必重跑數小時 |
| 投影（寫 `house_facility`） | `0.4`（所有類別相同） | 未經人工抽查的初值。每房平均 10.9 張圖，單張誤判會放大成整房多一個錯標籤；覺得太寬再調高 |

門檻存在 `detection_run.project_conf`，可用 `--project-conf` 覆寫（會一併寫回
run，之後不帶參數也沿用）：

```bash
uv run python scripts/detect_house_images.py --run-name yolo26m_c025 \
  --project-only --project-conf '{"default": 0.4, "mirror": 0.6}'
```

> 0.4 未經抽查驗證。要調高時建議先用 `detection_review.py` 抽樣，或直接看
> `export_detection_matrix.py` 的信心分佈。

### 人工抽查（取代拿標註資料算精確率）

```bash
uv run python scripts/detection_review.py --run-name yolo26m_c025 --per-bucket 15
```

* 每類 × 每個信心區間（0.25–0.4／0.4–0.5／0.5–0.6／0.6–0.8／0.8+）抽 15 個框。
* 輸出 `data/review/<run>/index.html`（圖片已畫框，可離線看）。
* 按「對／錯」後「匯出 JSON」，再：

```bash
uv run python scripts/detection_review.py --summarize data/review/yolo26m_c025/decisions.json
```

會印出每類每區間的精確率與建議門檻，最後一行是可直接貼給 `--project-conf` 的 JSON。
判讀結果存在瀏覽器 localStorage；`data/review/` 不進版控。

---

## 6. 操作步驟

```bash
cd wow_site

# 0) 只需要 YOLO 的最小相依（不含 CLIP／transformers／laya）
uv sync --extra detection-yolo

# 1) 確認模型與類別對照
uv run python scripts/detect_house_images.py --show-model

# 2) 先跑 300 張，確認方向、速度與結果
uv run python scripts/detect_house_images.py --run-name yolo26m_c025 --limit 300

# 3) 全量（可隨時 Ctrl-C；重下同一條即續跑）
caffeinate -is uv run python scripts/detect_house_images.py \
  --run-name yolo26m_c025 --batch 16 --no-project

# 4) 投影（可重複執行；調門檻後只要重跑這步）
uv run python scripts/detect_house_images.py --run-name yolo26m_c025 --project-only

# 5) 抽查與調門檻
uv run python scripts/detection_review.py --run-name yolo26m_c025
```

常用參數：

| 參數 | 說明 |
|---|---|
| `--model` | 模型 ID 或權重檔名；預設讀 `DETECTION_DEFAULT_MODEL` |
| `--run-name` | 同名可續跑；換模型請換名字 |
| `--batch` | 每次推論張數（預設 16） |
| `--limit` | 本次最多幾張（測試用） |
| `--house-id` | 只跑一間房 |
| `--retry-failed` | 重試 `attempts < 3` 的失敗圖 |
| `--no-project` | 跑完不投影 |
| `--project-only` | 只重建 `house_facility` |
| `--dry-run` | 只印待處理張數 |
| `--show-model` | 印出模型類別與中文對照 |

---

## 7. 投影規則

對「所有照片都已處理完」的房源（每張 `done`，或 `failed` 且 attempts 用盡）：

1. 刪除該房 `source = 'vision'` 的列。
2. 把該房所有圖的偵測框依 `project_conf` 過濾，同標籤取最大信心。
3. 依信心由高到低、再依標籤排序，寫回 `house_facility`（`sort_order` 從 0 起）。

`listing` 與 `vision` 各自從 0 排序；查詢時 `listing` 在前，同一標籤只回一次。
因此刊登資料已寫「冷氣」、偵測也看到冷氣時，頁面不會重複顯示，但明細表仍保留
偵測證據。

### Web 篩選（家具）

搜尋頁的家具篩選直接查 `app.image_detections`（take5 的推論結果），不經過
`wow.house_facility`：

* 條件是 `app.image_detections.label` 命中且
  `confidence >= settings.detection_min_confidence`；多個條件是 AND。
* `wow.house_facility(source='vision')` 仍供房東房源使用；`wow.house` 的 591
  房源已於 2026-11-03 清空，搜尋頁不受影響。
* `chair` 不開放：訓練樣本不足，API 的 `Literal` 沒有它，`?detected=chair`
  會回 422。
* `--project-only` 只重建 `wow.house_facility`，不影響搜尋頁的家具篩選。

---

## 8. 效能

M4（32 GB）以 MPS、yolo26m @640、batch 16 實測：

| 項目 | 數值 |
|---|---|
| 推論 | 約 45 ms／張（16 張 720 ms） |
| 含下載、解碼、寫 DB | 約 12–13 張／秒 |
| 全量 113,534 張 | 約 2.5 小時 |

首次推論會多花 1–2 秒初始化（Metal／cuDNN），跑長 job 時可忽略。
macOS 請用 `caffeinate -is` 避免休眠。

---

## 9. 已知限制

* **單張即時 API 只認 `wow.house_image`**：`POST /api/detection/analyze` 用
  `DetectionRepository.image_url()` 依 `(house_id, sort_order)` 反查
  `wow.house_image.url`。`wow.house_image` 現在只由房東流程寫入，591 房源沒有
  對應資料列；591 的批次推論請走 `scripts/infer.py`（寫 `app.image_detections`）。
* **`house_feature.has_*` 不會更新**：`requirements` 的**硬過濾**仍用
  `house_feature` 的布林欄位；偵測標籤另外走 `detected` 條件，只影響頁面顯示的
  `facilities`、照片篩選與卡片上的文字證據。把偵測結果回寫 `has_*` 是後續工作。
* **ETL 已移除**：`wow.house` 的 591 匯入管線自 2026-11-03 起不再存在；
  `house_image` 目前只由房東流程寫入，`wow.house_facility(source='vision')` 也只
  服務房東房源。
* **`chair` 樣本不足**：目前與其他類別同為 0.4；若之後抽查發現誤判，再單獨拉高。
* **不做照片證據**：`detections` 已存框，但 API 尚未回傳；需要時再開端點。

---

## 10. 匯出 Excel（每房物件信心）

```bash
cd wow_site
uv run python scripts/export_detection_matrix.py --run-name yolo26m_c025
```

輸出 `data/exports/detection_matrix_<run>.xlsx`（不進版控），三張工作表：

| 工作表 | 內容 |
|---|---|
| `偵測矩陣` | 一列一房：`source_listing_id`、`house_id`、18 個物件欄 |
| `物件統計` | 每物件的有值房數、占比、平均／最高／最低信心 |
| `說明` | run 參數、筆數、資料來源與判定規則 |

規則：

* 資料直接來自 `wow.image_detection`（`status = 'done'`），**不套用投影門檻**：
  推論門檻（0.25）以上的框全部原樣匯出，要看不同門檻的效果在 Excel 篩選即可。
* 每格是該房所有照片的 `max(conf)`；沒有就空白。
* 列的來源是 `image_detection`：有框的房有數字；**偵測過但零框的房仍會列出**
  （18 欄空白）；只有 `failed` 或沒跑過的房不出現。
* 不篩 `is_active`、不列沒有照片的房、不做 `photo_count` 欄位。
* `source_listing_id` 由 `house_image.storage_key → house` 取得，不信任
  `image_detection.house_id`（房源重建後可能過時）。
