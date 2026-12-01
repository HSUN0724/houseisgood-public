# Label Studio 標籤清理工具

透過 Label Studio API 移除標註（annotation）中**指定標籤**或**孤兒標籤**的標註框，
並可把「移除後變空」的標註還原成未標註。

- 程式：`scripts/label_studio/ls_remove_labels.py`
- 相依：Python 3.10+ 與 [loguru](https://github.com/Delgan/loguru)（以 [uv](https://docs.astral.sh/uv/) 管理環境，目錄下有 `pyproject.toml` 與 `uv.lock`）

## 這個工具解決什麼問題

Label Studio 的 Labeling Interface（`label_config`）若調整過標籤清單，舊標註裡可能還留著
「config 已經沒有定義」的標籤（俗稱孤兒標籤）。這些殘留會造成：

1. 儲存 Labeling Interface 時被擋下：

   ```
   Validation error: These labels still exist in annotations or drafts:
   electric fan (10 drafts)
   Please add labels to tag with name="label".
   ```

2. 標註資料與介面不一致，統計與訓練資料被污染。

2026-10 的 `electric fan` 事件就是這個情況：介面已經移除該標籤，但仍有 5 筆標註帶著它，
於是介面無法儲存。這個工具用來批次清理這類殘留。

## 環境需求

- Python 3.10 以上（環境用 [uv](https://docs.astral.sh/uv/) 管理）
- 可以連到 Label Studio 的網路
- 一組 Label Studio 的 **JWT refresh token**（見下節）

首次使用先建立環境（會依 `pyproject.toml` 安裝 `loguru`）：

```bash
cd scripts/label_studio
uv sync
```

以下範例都假設在 `scripts/label_studio/` 目錄執行。
若想從專案根目錄執行：

```bash
uv run --project scripts/label_studio python -m scripts.label_studio.ls_remove_labels --project 2 --summary
```

## 認證：取得 token

Label Studio 1.23 已停用舊版 API Token，直接拿 DB 裡的 token 打 API 會得到：

```
401 Authentication token no longer valid: legacy token authentication has been disabled for this organization
```

請改用 **JWT**：

1. 在 Label Studio 網頁登入後，用瀏覽器開發者工具 / Network 面板，
   或 `Account & Settings` 相關的 token 端點取得 `refresh` token。
2. 把 refresh token 放到環境變數（**不要寫進程式或文件**）：

   ```bash
   export LS_REFRESH="<你的 JWT refresh token>"
   ```

工具會自己用 `POST /api/token/refresh` 換 access token，效期 5 分鐘，過期會自動重取。
帳號權限需要 `annotations.view` / `annotations.change` / `annotations.delete`。

## 快速開始

```bash
cd scripts/label_studio          # 本工具的 uv 專案目錄
uv sync                          # 首次使用：建立環境並安裝 loguru
export LS_REFRESH="<你的 JWT refresh token>"

# 1) 先看標籤統計（唯讀，不寫入）
uv run ls_remove_labels.py --project 2 --summary

# 2) 看有哪些孤兒標籤（預設就是 dry-run）
uv run ls_remove_labels.py --project 2 --remove-orphans --dry-run

# 3) 確定沒問題才真的寫入
uv run ls_remove_labels.py --project 2 --remove-orphans --yes
```

`loguru` 由 `pyproject.toml` 宣告，`uv run` 會直接用該目錄的環境；
若環境不存在，`uv run` 也會自動建立（等同 `uv sync`）。

## 三種模式（互斥，三選一）

| 模式 | 說明 |
|---|---|
| `--remove-labels "a,b"` | 黑名單：移除這些標籤的框 |
| `--keep-labels "a,b"` | 白名單：只保留這些標籤，其餘框全部移除 |
| `--remove-orphans` | 移除「Labeling Interface（`label_config`）沒有定義」的標籤 |

一個 region 帶多個標籤時，預設只要**任一個**標籤命中就移除（`--mixed any`），
可用 `--mixed all` 改成「所有標籤都命中才移除」。

## 參數一覽

### 範圍

| 參數 | 說明 |
|---|---|
| `--project N` | 專案 id（建議直接給） |
| `--task a,b` | 限定 task id |
| `--annotation a,b` | 限定 annotation id |

### 行為

| 參數 | 預設 | 說明 |
|---|---|---|
| `--summary` | — | 只輸出標籤統計表（含 `in_config` 欄位），不寫入 |
| `--empty-policy delete\|keep\|skip` | `delete` | 移除後變空時：`delete` 直接刪除標註讓 task 回到未標註／`keep` 保留空標註／`skip` 跳過 |
| `--cleanup-existing-empty` | off | 連「本來就是空的」標註也一併還原成未標註 |
| `--origins manual,prediction,prediction-changed` | 全部 | 只處理這些來源的框 |
| `--mixed any\|all` | `any` | 多標籤 region 的判定方式 |
| `--source api\|db` | `api` | 列舉資料來源（見下節） |
| `--db-path PATH` | `./label_studio.sqlite3` | 本機快照路徑（僅 `--source db` 使用，可用 `LS_DB_PATH`） |
| `--concurrency N` | `12` | 併發請求數（annotation 抓取用） |
| `--page-size N` | `1000` | API 列舉每頁筆數 |
| `--include-drafts` | off | 一併清理 drafts：含目標標籤的 draft 會 `PATCH` 保留其他框，變空則刪除 |
| `--trim-label-config` | off | 把被移除的標籤從 `label_config` 一起移除（需先清完標註／drafts，否則會被 LS 驗證擋下） |
| `--live-check` / `--no-live-check` | on | 乾跑／寫入前是否向線上複驗 |

### 安全與輸出

| 參數 | 預設 | 說明 |
|---|---|---|
| `--dry-run` / `--yes` | dry-run | 真正寫入需要 `--yes` |
| `--no-confirm` | off | 略過寫入前的互動確認（排程用，請自行確保已備份） |
| `--backup-dir PATH` | `./label_studio_backup` | 備份與報表輸出位置（相對目前工作目錄） |
| `--report` / `--no-report` | on | 是否輸出 `report_<時間>.csv/.json` |
| `--log-level LEVEL` | `INFO` | loguru 等級：`DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `--log-file PATH` | — | 額外把 log 寫進檔案（含時間與等級） |
| `--base-url URL` | 專案預設 LS 網址 | 可用 `LS_BASE_URL` 覆寫 |
| `--refresh-token TOKEN` | — | 可用 `LS_REFRESH` 覆寫 |

### 環境變數

| 變數 | 用途 |
|---|---|
| `LS_REFRESH` | JWT refresh token（必填） |
| `LS_BASE_URL` | Label Studio 網址 |
| `LS_DB_PATH` | 本機 sqlite 快照路徑（`--source db` 用） |
| `LS_LOG_LEVEL` | loguru 等級（等同 `--log-level`） |
| `LS_LOG_FILE` | log 檔路徑（等同 `--log-file`） |

### log 輸出（loguru）

- 一律輸出到 **stderr**，格式刻意不加時間／等級前綴，讓統計表與清單維持對齊；
  嚴重程度靠顏色（TTY 時）與 `logger.warning` / `logger.error` / `logger.success` 區分。
- `--log-level WARNING` 可以只看警告與錯誤；`DEBUG` 會多出請求層級的細節。
- `--log-file path.log` 會額外寫一份含時間戳與等級的紀錄（UTF-8）。
- 沒有 loguru 時，程式會直接提示要以 uv 建立環境後再執行。

## 資料來源：api 與 db 的差別

`--source` 只影響**列舉候選標註**的方式；不論哪一種，寫入前都會逐筆向線上複驗，
所以不會因為快照過期而誤改。

| | `api`（預設） | `db` |
|---|---|---|
| 來源 | Label Studio API | 本機 `label_studio.sqlite3` 快照 |
| 是否為最新狀態 | 永遠最新 | 取決於快照新舊 |
| 是否需要快照檔 | 不需要 | 需要 |
| 概略時間（2026-10 實測，3,021 筆標註） | **約 9–10 分鐘** | 秒級（僅複驗受影響的標註） |

`api` 模式的列舉方式：

1. **只列有標註的 task**：`GET /api/tasks/?project=N&query=<DM filter>`
   （filter 條件 `filter:tasks:total_annotations > 0`；實測 2,983 個 task 只要 3 頁、約 1 秒；
   不用 filter 要列 113,602 個 task、114 頁、6 分鐘）
2. 對這些 task 逐筆 `GET /api/tasks/{id}/annotations/` 取標註內容（約 3,000 次呼叫，
   這台伺服器會序列化查詢，**加併發沒有幫助**，約 8–9 分鐘）

> 註 1：`?fields=all` 回傳的 `annotations_results` 是**非標準 JSON 字串**（key 沒有引號），
> 因此仍以逐筆取回的結果為準。
> 註 2：若 filter 不被支援（舊版 LS），會自動退回全專案列舉。

### drafts 的列舉（`--include-drafts`）

1. 用 DM filter `filter:tasks:draft_exists == true` 找出「有 draft 的 task」（實測單頁完成）
2. 對每個 task 逐一 `GET /api/tasks/{id}/drafts` 取回完整內容

> ⚠️ **不要**依賴列表 `?fields=all` 的 `drafts` 欄位：實測線上 7 筆 draft 它只回 1 筆，
> 會漏掉需要清理的 draft（2026-10 實際踩過這個坑）。另外 LS 的這個路由**沒有結尾斜線**，
> 加 `/` 會得到 404。

## 安全機制

1. **預設 dry-run**：不加 `--yes` 絕不寫入。
2. **寫入前互動確認**：顯示「先備份伺服器 DB」的提醒，要求輸入 `y` 才繼續。
   - 輸入其他內容或直接 Enter → 中止
   - stdin 不是終端機（pipe／cron）且沒有 `--no-confirm` → 直接中止
   - `--no-confirm` → 跳過確認（給排程用）
3. **寫入前備份**：受影響的 annotation 原始 JSON 存到 `./label_studio_backup/`。
4. **逐筆線上複驗**：寫入前重新 `GET` 該筆標註，與列舉時的內容比對，
   不一致就跳過並記錄（避免蓋掉別人正在做的修改）。
5. **變空的處理**：移除後會變空的標註預設直接刪除（`--empty-policy delete`），
   Label Studio 會自動把 task 還原成未標註（`is_labeled=false`、`total_annotations` 重新計算）。
6. **失敗即停**：任何一筆寫入失敗就停止，不做部分重試。
7. **寫後驗證**：逐筆重新 `GET`，比對「保留的 region id 集合」是否與預期一致。

## 輸出檔案（輸出到 `--backup-dir`）

| 檔案 | 內容 |
|---|---|
| `annotations_before_<時間>.json` | 寫入前，受影響標註的完整 JSON |
| `removed_regions_<時間>.json` | 這次被移除的 region（含標籤與座標），可回溯 |
| `report_<時間>.csv` / `.json` | 逐筆結果：annotation、task、動作、移除標籤與 region id、狀態、驗證結果 |

`label_studio_backup/` 已列入 `.gitignore`，不會進版控。

## 上線前檢查（Checklist）

清理線上資料前，建議照這個順序走（在 `scripts/label_studio/` 目錄執行，或改用前綴
`uv run --project scripts/label_studio python -m scripts.label_studio.ls_remove_labels`）：

> **執行時間參考（2026-10 實測）**
> * 列舉（api、用 filter 只列有標註的 task）：數秒
> * 逐筆取回 annotation：2,983 筆約 8–9 分鐘（此站伺服器會序列化查詢，併發無效）
> * 寫入階段：每筆「線上複驗 + PATCH/DELETE」約 1.6 秒 → 2,400 筆約 **60–65 分鐘**
> * 中途被中斷時，**直接重跑同一道指令即可續跑**（已清乾淨的標註會被判定為 noop 自動跳過）

```bash
# 0) 備份伺服器上的資料庫（在伺服器執行）
ssh <user>@<server> 'cp "$DB" "$DB.bak-$(date +%Y%m%d_%H%M%S)"'
#    $DB 通常是 ~/.label-studio/label_studio.sqlite3
#    找不到時：find / -name "label_studio.sqlite3" 2>/dev/null

# 1) 標籤統計（唯讀）
uv run ls_remove_labels.py --project 2 --summary

# 2) 乾跑，確認影響清單
uv run ls_remove_labels.py --project 2 --remove-orphans --dry-run

# 3) 真的寫入（會互動確認）
uv run ls_remove_labels.py --project 2 --remove-orphans --yes

# 4) 事後驗證：再跑一次乾跑，應該顯示「沒有需要處理的項目」
uv run ls_remove_labels.py --project 2 --remove-orphans --dry-run
```

## 常見 SOP

```bash
# 只留特定標籤（其餘全刪），先乾跑
uv run ls_remove_labels.py --project 2 \
  --keep-labels "bed,chair,table,sofa,wardrobe" --dry-run

# 刪掉指定的幾個標籤
uv run ls_remove_labels.py --project 2 \
  --remove-labels "exhaust fan,Shower head" --dry-run

# 清理「已經是空的」標註，讓那些 task 回到未標註
uv run ls_remove_labels.py --project 2 \
  --cleanup-existing-empty --empty-policy delete --dry-run
```

## 疑難排解

### 1. `401 legacy token authentication has been disabled`

舊版 API Token 已停用，請改用 JWT refresh token（見「認證」一節）。

### 2. `Validation error … still exist in annotations or drafts`

Label Studio 的這個檢查**不是即時掃描標註**，而是讀 `project.summary` 的兩個計數器：

```python
created_labels = merge_labels_counters(summary.created_labels, summary.created_labels_drafts)
if not set(labels_from_data).issubset(config_labels):
    raise ValidationError('These labels still exist in annotations or drafts: ...')
```

所以訊息裡的「(N drafts)」可能只是**計數器殘值**，實際上未必有 draft 含該標籤。
處理順序：

1. 用本工具 `--remove-orphans` 清掉真正殘留在標註裡的框。
2. 若錯誤訊息仍在，就是計數器沒更新（見下一點）。

### 3. ⚠️ 不要用 `POST /api/projects/{id}/summary/reset/`（LS 1.23.2 在 SQLite 有 bug）

`summary/reset` 會重算 `created_labels` / `created_labels_drafts`，但 1.23.2 的
`label_studio/projects/models.py` 有一段錯誤：

```python
if from_name not in self.created_labels:   # 應為 labels，卻寫成 self.created_labels
    labels[from_name] = dict()             # 每筆 region 都把標籤字典清空
```

reset 會先把計數器歸零，於是迴圈每一筆都觸發「清空」，最後**只剩最後一個 region 的標籤**
（PostgreSQL 走 atomic SQL 分支不受影響；SQLite 才會踩到）。實測結果：

| 計數器 | reset 後 | 原因 |
|---|---|---|
| `created_labels` | `{"window": 1}` | 最大 annotation 的最後一個 region 標籤是 `window` |
| `created_labels_drafts` | `{"Shower head": 1}` | 最大 draft 的最後一個 region 標籤是 `Shower head` |

**正確的修法**是直接在伺服器上把兩個欄位改回實算值（先備份 DB）：

```bash
cp label_studio.sqlite3 label_studio.sqlite3.bak-$(date +%Y%m%d_%H%M%S)
sqlite3 label_studio.sqlite3 <<'SQL'
UPDATE projects_projectsummary
   SET created_labels        = '{"label": {"light": 2397, "window": 1794, ...}}',
       created_labels_drafts = '{"label": {"light": 23, "door": 11, ...}}'
 WHERE project_id = 2;
SQL
# 之後重啟 Label Studio
```

驗證：

```bash
sqlite3 label_studio.sqlite3 "SELECT json_valid(created_labels), json_valid(created_labels_drafts),
  json_extract(created_labels,'\$.label.electric fan') FROM projects_projectsummary WHERE project_id=2;"
```

計數器的正確值可以這樣取得：用 `--summary` 看每個標籤的 region 數（標註），
drafts 則需另外統計 `tasks_annotationdraft.result`。

### 4. 計數器漂移

`created_labels` 這類累積式計數器可能慢慢偏離實際值（本專案曾觀測到 6 個標籤各少 1）。
因此**不要**把「LS 的驗證訊息」當成唯一依據；本工具的 `--remove-orphans` 是直接掃真實標註內容。

## 附錄：2026-10 實際處置紀錄

| 項目 | 內容 |
|---|---|
| 專案 | Label Studio project 2（`AIPE04_laterterm`），113,602 個 task、3,069 筆標註 |
| 問題 | `electric fan` 已從 Labeling Interface 移除，但 5 筆標註仍有該標籤；介面因 Validation error 無法儲存 |
| 處置 1 | 移除 5 筆標註中的 `electric fan` 框（同筆其他框保留），受影響 annotation：`1250 / 1257 / 1259 / 1264 / 1272` |
| 處置 2 | 刪除 48 筆「已經是空的」標註，對應 task 全部還原成未標註 |
| 處置 3 | 誤用 `summary/reset` 導致計數器被清成只剩 1 個標籤，之後以 SQL 修回實算值 |
| 驗證 | 重新 `GET` 線上資料：`electric fan` 為 0、保留的 region id 完全一致、`POST /api/projects/2/validate/` 回 200 |

過程中發現的結論：

- 該站是 **SQLite** 後端（因此會踩到上述 `summary/reset` bug）
- 舊版 API Token 認證已被組織停用，必須用 JWT
- 遠端下載的 `label_studio.sqlite3` 快照可能落後；用 `--source api`（預設）可避免依賴快照
