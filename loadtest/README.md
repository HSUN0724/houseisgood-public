# WOW 挖屋壓力測試

對 `wow.idv.tw` 的匿名唯讀流量做容量基準、斷點、長時間穩定與前端 TTFB 量測。
**正式站沒有 staging**，所有加壓情境都必須先取得站方同意，並在離峰時段執行。

## 前置

- 壓測機：與伺服器同內網（本機 `<loadtest-host-ip>` → 伺服器 `<server-lan-ip>`）
- k6：預設找 `/tmp/opencode/bin/k6`，也可用 `K6_BIN=/path/to/k6`
- SSH：`student@<server-lan-ip>` 需可用金鑰登入，且 `sudo -u postgres psql` 可執行（監控用）

```bash
# 只裝一次
curl -sSL -o /tmp/opencode/k6.tar.gz \
  https://github.com/grafana/k6/releases/download/v2.3.0/k6-v2.3.0-linux-amd64.tar.gz
tar xzf /tmp/opencode/k6.tar.gz -C /tmp/opencode
mkdir -p /tmp/opencode/bin && cp /tmp/opencode/k6-v2.3.0-linux-amd64/k6 /tmp/opencode/bin/k6
```

## 執行

```bash
./run.sh smoke              # 低風險：每種端點各打幾次，驗證 payload
CONFIRM=1 ./run.sh load     # 容量基準：10 RPS 分四階爬升（約 13.5 分）
CONFIRM=1 ./run.sh stress   # 找斷點：10 RPS 起每 2 分 +25%，最高 30 RPS
CONFIRM=1 ./run.sh soak     # 長時間：5 RPS、30 分鐘
CONFIRM=1 ./run.sh frontend # 前端 HTML TTFB：nginx 入口、2 RPS、5 分鐘
```

常用覆寫：

```bash
TARGET_RPS=6 CONFIRM=1 ./run.sh load
TARGET_RPS=5 DURATION=60m CONFIRM=1 ./run.sh soak
BASE_URL=https://wow.idv.tw CONFIRM=1 ./run.sh load   # 連 nginx 一起量
MAX_VUS=200 CONFIRM=1 ./run.sh stress
```

`run.sh` 的前置檢查會確認：

1. 健康檢查 200
2. 伺服器 load1 低於 3.5（可用 `FORCE=1` 覆寫）
3. `wow.admin_job` 沒有 `pending` / `running`（可用 `FORCE=1` 覆寫）

每次執行會同時啟動 `monitor/sample.sh`，把伺服器指標寫到
`results/monitor-<mode>-<timestamp>.csv`；k6 的 summary、raw JSON 與 log
也都在 `results/`。

## 情境與流量模型

| 情境 | 檔案 | 內容 |
|---|---|---|
| smoke | `k6/scenarios/smoke.js` | 每種端點各一筆，驗證 JSON 形狀 |
| load | `k6/scenarios/api-mix.js` | 四階爬升到 `TARGET_RPS`，量 SLO 容量 |
| stress | `k6/scenarios/stress.js` | 每 2 分鐘 +25%，最高 3× 目標，找斷點 |
| soak | `k6/scenarios/soak.js` | 固定 RPS，觀察記憶體／連線池漂移 |
| frontend | `k6/scenarios/frontend.js` | `/`、`/search`、`/listing/{id}` HTML TTFB + 同源 API |

匿名唯讀混合比例（總和 100%）：

| 端點 | 權重 |
|---|---|
| `POST /api/search`（一般條件＋少量無條件） | 48% |
| `POST /api/search`（`near_places` 地標） | 10% |
| `POST /api/search/map` | 10% |
| `POST /api/search/rank` | 10% |
| `GET /api/listings/{id}` | 10% |
| `POST /api/search/rent-median` | 5% |
| `GET /api/meta` | 5% |
| `GET /api/health` | 2% |

**刻意不測**：登入/註冊、收藏、AI 助手（Gemini 成本與 20 次/小時限制）、
房東上傳/YOLO/NSFW、所有 admin 端點。這些要另外排時段，避免污染一般流量。

## 門檻與中止

定義在 `k6/config.js`：

- 全部請求 5xx 失敗率 < 0.5%（超過 30 秒就 abort）
- 全域 p95 < 1,000 ms、p99 < 3,000 ms（超過就 abort）
- 一般搜尋 p95 < 300 ms、p99 < 800 ms
- 地圖 p95 < 800 ms、p99 < 2,000 ms
- 地標搜尋／排名 p95 < 500 ms
- 前端 HTML TTFB p95 < 500 ms（詳情頁 800 ms）

## 結果分析

```bash
python3 analysis/summarize.py results/k6-load-<timestamp>.json \
  results/monitor-load-<timestamp>.csv
```

監控 CSV 欄位：`epoch, load1, cpu_busy_pct, cpu_iowait_pct, mem_avail_mb,
backend_rss_mb, backend_cpu_pct, frontend_rss_mb, frontend_cpu_pct, pg_cpu_pct,
pg_total, pg_active, pg_idle, pg_waiting, pg_longest_active_s`。

### 已知限制

- `frontend` 情境只量 HTML/API，不執行 JS。LCP/CLS 與 hydration 需用
  Playwright 或 k6 browser，且只能用 3–5 個 browser VU（瀏覽器本身很吃資源）。
- k6 的 `maxVUs` 若太低，高延遲時會出現 `dropped_iterations`，看起來像
  client 端限制；找斷點時建議 `MAX_VUS=200`。
- 正式站只有 1 個 uvicorn worker，壓力會直接影響真實使用者；不要在上班時間跑。
- 每天 03:00 有資料庫備份，請避開 02:50–03:30。
