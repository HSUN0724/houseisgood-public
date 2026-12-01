# 正式站維運手冊

`server.wow.idv.tw`（`<server-lan-ip>`）的部署、重啟、驗證與故障排除。
開發環境的操作請看 [`wow_site/README.md`](../../wow_site/README.md)。

---

## 1. 主機概況

| 項目 | 內容 |
|---|---|
| 主機 | `server.wow.idv.tw` = `<server-lan-ip>`（tailscale `<tailscale-ip>`） |
| OS | Ubuntu 26.04.1 LTS，systemd 259 |
| 使用者 | `student`（**sudo 免密碼**） |
| 專案目錄 | `/home/student/houseisgood`（追蹤 `main`） |
| 後端工作目錄 | `/home/student/houseisgood/wow_site` |
| 前端工作目錄 | `/home/student/houseisgood/wow_site/frontend` |
| Python | `wow_site/.venv`（3.12） |
| Node | nvm 的 `v24.22.1`（**系統沒有 `/usr/bin/node`**） |
| 資料庫 | PostgreSQL 18 同機，unit `postgresql@18-main` |
| nginx | 同機，`/etc/nginx/sites-available/wow` |
| 磁碟 | `/` 124G（系統＋PostgreSQL＋程式）<br>`/data` 150G XFS（SeaweedFS 物件儲存，PVE `scsi1`） |

### 網路路徑（重要）

```
外網 ──► <gateway-host> (<gateway-ip>) ─┬─► <server-lan-ip>:3000 / :8000
                                             └─► <server-lan-ip>:8333（本機 nginx，只准讀）
內網 ──► wow.idv.tw (<server-lan-ip>:443) ──► 本機 nginx ──► 127.0.0.1:3000 / :8000 / :8333
```

外網那條的前端與 API **不經過本機 nginx**，直接打應用埠。所以 `wow-backend` /
`wow-frontend` 必須綁 `0.0.0.0`，**不可改綁 `127.0.0.1`**，否則外網會斷。

圖片是例外：外網走 `<server-lan-ip>:8333`，由本機 nginx 接下（只准
`GET`/`HEAD`/`OPTIONS`）再轉給 loopback 的 SeaweedFS。
設定在 [`wow_site/deploy/nginx/wow-rental-images-lan.conf`](../../wow_site/deploy/nginx/wow-rental-images-lan.conf)，
部署時複製到 `/etc/nginx/conf.d/`。

> `<front-door-host>`（`<front-door-ip>`）**不在這條路徑上**，不要誤改。

nginx upstream 設定在 `/etc/nginx/conf.d/wow-upstreams.conf`：

```nginx
upstream wow_frontend { server 127.0.0.1:3000; keepalive 32; }
upstream wow_backend  { server 127.0.0.1:8000; keepalive 32; }
upstream wow_seaweedfs { server 127.0.0.1:8333; keepalive 16; }
```

---

## 2. 服務總覽

| Unit | 程序 | 埠 | 啟動時間常數 |
|---|---|---|---|
| `wow-backend` | `uvicorn backend.main:app` | 8000 | `RestartSec=3`、`TimeoutStopSec=30` |
| `wow-frontend` | `next start` | 3000 | `RestartSec=3`、`TimeoutStopSec=20` |
| `wow-worker` | `python -m scripts.admin_job_worker` | — | `RestartSec=10`、`KillMode=mixed`、`TimeoutStopSec=300` |
| `wow-seaweedfs` | `weed server`（master＋volume＋filer＋S3 gateway） | 8333 / 9333 / 8080 / 8888 | `RestartSec=5`、`TimeoutStopSec=120` |

- unit 檔在 [`wow_site/deploy/systemd/`](../../wow_site/deploy/systemd/)，**有進版控**。
  `/etc/systemd/system/` 是部署後的副本，兩者應保持一致。
- `.env` 由 pydantic 的 `env_file=".env"` 從 **CWD** 讀取，所以 unit 只設
  `WorkingDirectory`、**不設 `EnvironmentFile`**。
- `scripts/nsfw_daemon.py` **不是獨立 unit**：後端啟動 warmup 時會自己把它拉起來
  （`ppid` 為 backend），重開機後會自動恢復，不需要額外處理。
- 全部 `Restart=always`，掛掉會自動重啟；`NoNewPrivileges=true`。

### 物件儲存（SeaweedFS）

房源圖片與偵測模型放在本機 SeaweedFS 的 S3 gateway，**不再依賴外部節點**
（舊的 `<tailscale-ip>:8333` 是家用 Windows 桌機，已停用）。

| 項目 | 內容 |
|---|---|
| 版本 | 4.54（`/usr/local/bin/weed`） |
| 資料目錄 | `/data/seaweedfs`（獨立 XFS 資料碟，`noatime`） |
| 執行身分 | 系統使用者 `seaweed` |
| unit | `wow_site/deploy/systemd/wow-seaweedfs.service`（有進版控） |
| bucket | `rental-images`（房源圖）、`wow-models`（模型權重） |

**綁定位址**：`weed server` 是單一行程，`-ip.bind` 對 master / volume / filer /
S3 gateway **一起生效**，而 9333 / 8080 / 8888 沒有任何驗證（可刪 volume）。
所以 weed 一律 `-ip=127.0.0.1 -ip.bind=127.0.0.1`，對外只留兩個 nginx 入口：

| 入口 | 位置 | 權限 |
|---|---|---|
| `wow.idv.tw/rental-images/` | `sites-available/wow` | GET/HEAD（沿用站台 vhost） |
| `<server-lan-ip>:8333` | `conf.d/wow-rental-images-lan.conf` | 只准 GET/HEAD/OPTIONS |

後端寫入（房東上傳）走 `S3_ENDPOINT=http://127.0.0.1:8333`，不經過 nginx，
所以限制讀取方法不影響上傳。

驗證方式：

```bash
sudo ss -lntp | grep -E ":(8333|9333|8080|8888)"
# weed 四個埠都要是 127.0.0.1；只有 nginx 會出現 <server-lan-ip>:8333

curl -s -o /dev/null -w "%{http_code}\n" -X PUT --data x \
  http://<server-lan-ip>:8333/rental-images/_t.txt      # 必須 403
```

**`-volume.max=30`**：預設 8 個 volume 會被 `rental-images` 佔滿，導致
`wow-models` 拿不到 writable volume、寫入回 `500 InternalError`。每個 volume
上限 30 GB，30 個＝900 GB 邏輯容量，實際受 150 GB 資料碟限制。

```bash
# 狀態與容量
curl -s http://127.0.0.1:9333/dir/status | python3 -m json.tool | head -40
df -h /data

# bucket 操作
echo "s3.bucket.list" | weed shell -master=127.0.0.1:9333

# 重啟
sudo systemctl restart wow-seaweedfs
```

`/data` 與 `/` 分開，圖片成長不會擠爆 PostgreSQL 的檔案系統；開機時
`Requires=data.mount`，資料碟掛不上就不會啟動，避免寫到根目錄。

---

## 3. 日常部署

### 後端有改動

```bash
cd /home/student/houseisgood
git pull

cd wow_site
.venv/bin/alembic upgrade head          # 有 migration 才需要
sudo systemctl restart wow-backend wow-worker
```

> **一定要重啟 `wow-worker`**，否則它會繼續跑舊程式碼。
> **一定要重啟 `wow-backend`**，否則後台儀表板的 migration 版本不會更新
> （`admin_dashboard_service.alembic_head()` 有 `@lru_cache`）。

### 前端有改動

```bash
cd /home/student/houseisgood
git pull

cd wow_site/frontend
npm ci
npm run build
sudo systemctl restart wow-frontend
```

`next start` 需要先 `npm run build`，沒有 `.next/` 會直接起不來。

### 只改 `.env`

```bash
cd /home/student/houseisgood/wow_site
sudo systemctl restart wow-backend    # worker 若也讀同一個 .env 就一起重啟
```

`EnvironmentFile` 沒有被使用，所以**不必** `daemon-reload`。

### 只改 unit 檔

```bash
cd /home/student/houseisgood/wow_site
sudo cp deploy/systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl restart wow-backend wow-frontend wow-worker
```

### 只改 nginx 設定

```bash
cd /home/student/houseisgood/wow_site
sudo cp deploy/nginx/*.conf /etc/nginx/conf.d/
sudo nginx -t && sudo systemctl reload nginx
```

`/etc/nginx/sites-available/wow`（站台 vhost）目前**沒有**進版控，改動前先備份到
`/root/`。

### 模型權重（手動下載）

模型檔放在 SeaweedFS 的獨立 bucket `wow-models`（nginx 不代理，不經網站對外），
**不隨部署自動更新**。新機器、清空 `data/models/`、或更換權重後執行：

```bash
cd /home/student/houseisgood/wow_site
uv run python -m scripts.fetch_models           # 只補缺少或 sha256 不符的
uv run python -m scripts.fetch_models --force   # 四個檔全部重新下載
```

- 連線沿用 `.env` 的 `S3_ENDPOINT`（正式站為 `http://127.0.0.1:8333`，即本機
  `wow-seaweedfs`）／`S3_ACCESS_KEY_ID`／`S3_SECRET_ACCESS_KEY`；
  目的地是 `DETECTION_MODEL_DIR`（正式站預設 `data/models/`）。
- 每個檔案下載後會驗 sha256，失敗不會覆蓋既有檔案；四個檔會逐一嘗試，
  exit code 非 0 表示有檔案沒抓成功。
- 換權重時：更新 `backend/persistence/storage/models.py` 的 `ARTIFACTS`
  （sha256／size）→ 上傳新檔到對應 key → 再跑 `--force`。

---

## 4. 服務操作

```bash
# 狀態
systemctl status wow-backend --no-pager
systemctl is-active  wow-backend wow-frontend wow-worker
systemctl is-enabled wow-backend wow-frontend wow-worker

# 啟停
sudo systemctl restart wow-backend
sudo systemctl stop    wow-worker
sudo systemctl start   wow-worker

# log（即時）
journalctl -u wow-backend -f
journalctl -u wow-worker  -f --since "10 min ago"
journalctl -u wow-frontend -n 50 --no-pager

# 只看今天的錯誤
journalctl -u wow-backend --since today -p err --no-pager
```

`SyslogIdentifier` 已設為 unit 名稱，journald 內可直接用 `wow-backend[pid]` 過濾。

---

## 5. 部署後驗證清單

```bash
# 內網入口（nginx）
curl -s -o /dev/null -w "%{http_code}\n" https://wow.idv.tw/api/meta   # 200
curl -s -o /dev/null -w "%{http_code}\n" https://wow.idv.tw/           # 200

# 外網路徑（<gateway-host> 打的目標）
curl -s -o /dev/null -w "%{http_code}\n" http://<server-lan-ip>:8000/api/meta   # 200
curl -s -o /dev/null -w "%{http_code}\n" http://<server-lan-ip>:3000/           # 200
curl -s -o /dev/null -w "%{http_code}\n" "http://<server-lan-ip>:8333/rental-images/591/10067957/10067957_001.jpg"  # 200
curl -s -o /dev/null -w "%{http_code}\n" -X PUT --data x \
     http://<server-lan-ip>:8333/rental-images/_t.txt                            # 403

# 後台與搜尋
curl -s -o /dev/null -w "%{http_code}\n" https://wow.idv.tw/admin/login
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8000/api/search \
     -H "Content-Type: application/json" -d '{"page":1}'
```

**兩個入口都要測** —— 內外網走不同路徑，只測一邊會漏掉。

worker 是否活著：

```bash
cd /home/student/houseisgood/wow_site
.venv/bin/python - <<'PY'
from sqlalchemy import text
from backend.persistence.db.session import SessionLocal
with SessionLocal() as s:
    print(s.execute(text(
        "select worker_id, now()-last_seen_at from wow.admin_worker "
        "order by last_seen_at desc limit 3")).fetchall())
PY
```

最後一筆應在數十秒內。後台若顯示「沒有 worker 在線」，就是 worker 沒起來。

模型權重是否齊全（應全部顯示「已存在」）：

```bash
cd /home/student/houseisgood/wow_site
uv run python -m scripts.fetch_models
```

---

## 6. 重開機

三個 unit 都是 `enabled`，開機自動啟動，不需要手動介入。

```bash
sudo reboot
# 約 40～60 秒後回來
who -b && uptime -p
systemctl is-active wow-backend wow-frontend wow-worker
```

開機順序由 unit 的 `After=` 控制：backend / worker 會等
`network-online.target` 與 `postgresql@18-main.service`。

**已知行為**：backend 啟動時會先做 detection 與 nsfw warmup（約 20 秒），
這段時間 `/api/meta` 可能還沒 ready，屬正常。

---

## 7. 回滾

### 回到 tmux 手動啟動（systemd 有問題時）

```bash
sudo systemctl disable --now wow-backend wow-frontend wow-worker

cd /home/student/houseisgood/wow_site
tmux new -s 'wow site'
# 三個 pane：
#   uv run uvicorn backend.main:app --host 0.0.0.0
#   (cd frontend && npm exec next start -H 0.0.0.0)
#   uv run python -m scripts.admin_job_worker
```

unit 檔留著不刪，隨時可以再 `enable --now` 切回來。

### 退回舊版程式碼

```bash
cd /home/student/houseisgood
git log --oneline -10          # 找目標 commit
git checkout <commit>
cd wow_site && .venv/bin/alembic downgrade <revision>   # 若含 schema 變更
sudo systemctl restart wow-backend wow-worker
```

前端要一併重建（`npm run build`）才會回到舊版畫面。

---

## 8. 資料庫備份與還原

備份由**後台的批次任務**執行（`scripts/backup_database.py`），不另外寫 cron。
後台每跑一次就是一筆 `wow.admin_job` 紀錄，`log_tail` 直接看得到結果。

### 設定（部署後做一次）

1. `/admin/jobs` → **新增任務** → 腳本選「資料庫備份」
2. 參數 `keep_days=14`（保留 14 天，最新一份一律保留）
3. 儲存後按 **立即執行**，確認 `log_tail` 出現：

   ```text
   [backup] 完成 wow-20261105-030000.dump
   [backup] 大小 46.1 MB、TOC 272 項、耗時 6.5 秒
   [backup] sha256 …
   ```

4. 排程設為 `calendar`、每天 **03:00**
5. 在任務的通知設定加入收件人（失敗時寄信，冷卻 30 分鐘）

> 任務定義存在資料庫，**DEV 與 PROD 要各自建一次**。

### 檔案

| 項目 | 值 |
|---|---|
| 目錄 | `~/houseisgood/wow_site/data/backups/`（`700`） |
| 檔名 | `wow-YYYYmmdd-HHMMSS.dump`（`600`） |
| 格式 | `pg_dump --format=custom`（`-Fc`） |
| 大小 | 資料庫 290 MB → 壓縮後約 **46 MB**（實測 2026-11-04） |
| 保留 | 14 天，約 650 MB |

```bash
ls -l ~/houseisgood/wow_site/data/backups/
du -sh ~/houseisgood/wow_site/data/backups/
```

**這些檔案含會員個資與 session**：不進版控、不提供下載、不要複製到共用目錄。

### 手動執行（不經後台）

```bash
cd /home/student/houseisgood/wow_site
.venv/bin/python -m scripts.backup_database --dry-run    # 只檢查環境
.venv/bin/python -m scripts.backup_database --keep-days 14
```

### 還原演練（建議每季一次）

實測資料（2026-11-04）：dump 46 MB、TOC 272 項、`pg_restore` 約 6 秒，
`wow.house` / `lateterm.listing` / `app.image_detections` / `wow.admin_users`
筆數與正式庫完全一致。

```bash
cd /home/student/houseisgood/wow_site
DUMP=$(ls -1 data/backups/wow-*.dump | tail -1)

# 1. 看 dump 內容
pg_restore --list "$DUMP" | head

# 2. 複製一份給 postgres 讀（data/backups 是 700，postgres 進不去）
sudo install -m 600 -o postgres -g postgres "$DUMP" /tmp/wow-restore.dump

# 3. 建立暫存庫並還原（一定要用 postgres，見下方說明）
sudo -u postgres createdb wow_restore_test
sudo -u postgres pg_restore --no-owner --no-privileges \
    -d wow_restore_test /tmp/wow-restore.dump

# 4. 抽查筆數（與正式庫比對）
sudo -u postgres psql -d wow_restore_test -tAc \
    "select (select count(*) from wow.house),
            (select count(*) from lateterm.listing),
            (select count(*) from app.image_detections)"

# 5. 清理
sudo -u postgres dropdb wow_restore_test
sudo rm -f /tmp/wow-restore.dump
```

**為什麼要用 `postgres` 而不是 `student`**：PostGIS 安裝在 **`lateterm`
schema**（不是 `public`），dump 裡的 `CREATE EXTENSION postgis` 需要超級
使用者。用 `student` 還原會出現 `type "lateterm.geometry" does not exist`，
接著所有空間表與索引都會失敗（實測 233 個錯誤）。

### 正式還原（真的發生問題時）

用「還原到新庫再改名」而不是 `--clean` 蓋掉現有庫，避免 PostGIS 相依物件
被拆掉一半。

```bash
sudo systemctl stop wow-backend wow-worker

# 1. 保留現況
sudo -u postgres pg_dump -Fc -f /tmp/wow-before-restore.dump wow

# 2. 還原到新庫
sudo install -m 600 -o postgres -g postgres \
    ~/houseisgood/wow_site/data/backups/wow-YYYYmmdd-HHMMSS.dump /tmp/wow-restore.dump
sudo -u postgres createdb wow_new
sudo -u postgres pg_restore --no-owner --no-privileges -d wow_new /tmp/wow-restore.dump

# 3. 確認筆數後交換（連線必須先全部關閉）
sudo -u postgres psql -c "alter database wow rename to wow_broken"
sudo -u postgres psql -c "alter database wow_new rename to wow"

# 4. 收尾
cd ~/houseisgood/wow_site && .venv/bin/alembic upgrade head
sudo systemctl start wow-backend wow-worker
```

還原後務必確認：`:8000/api/meta` 200、`https://wow.idv.tw/` 200、
後台儀表板的 migration 版本與程式 head 一致。

確認沒問題後再刪掉 `wow_broken` 與 `/tmp` 的暫存檔。

---

## 9. 維護注意事項

### 慢查詢日誌（>200ms）

`log_min_duration_statement = '200ms'`，設定在
`/var/lib/postgresql/18/main/postgresql.auto.conf`（由 `ALTER SYSTEM` 寫入）。
reload 即生效，不必重啟 PostgreSQL：

```bash
sudo -u postgres psql -d wow -c "ALTER SYSTEM SET log_min_duration_statement = '200ms'"
sudo -u postgres psql -d wow -c "SELECT pg_reload_conf()"
sudo -u postgres psql -d wow -tAc "SHOW log_min_duration_statement"   # 200ms
```

查詢：

```bash
# 最近的慢查詢
sudo grep 'duration:' /var/log/postgresql/postgresql-18-main.log | tail -50

# 只看 wow-backend 發出的（PGAPPNAME）
sudo grep 'wow-backend.*duration:' /var/log/postgresql/postgresql-18-main.log | tail -20
```

門檻演進：`300ms`（2026-11-06 之前）→ **`200ms`**（2026-11-06，搜尋／排名
優化後一般路徑都 < 150ms）。API 的目標仍是 300ms 以內；200ms 是提早發現
回歸的預警線。

### 升級 Node 一定要改 unit

`wow-frontend.service` 的 `ExecStart` **寫死了 node 絕對路徑**：

```
/home/student/.nvm/versions/node/v24.22.1/bin/node
```

這台只有 nvm 的 node，`/usr/bin/node` 不存在，且 systemd 不讀 `.bashrc`。
`~/.nvm/bash_completion` 只是補齊腳本，**無法**解決 PATH 問題。

升級步驟：

```bash
nvm install <新版>
# 改 wow_site/deploy/systemd/wow-frontend.service 的 node 路徑
sudo cp deploy/systemd/wow-frontend.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl restart wow-frontend
```

### 重啟 worker 會中斷執行中的任務

`KillMode=mixed` 讓 SIGTERM 只送給主行程，worker 會把握在手上的任務標成
`failed`；超過 `TimeoutStopSec=300`（5 分鐘）才 SIGKILL 整個 cgroup。

重啟前先確認沒有任務在跑：

```bash
cd /home/student/houseisgood/wow_site
.venv/bin/python - <<'PY'
from sqlalchemy import text
from backend.persistence.db.session import SessionLocal
with SessionLocal() as s:
    print(s.execute(text(
        "select job_id, job_key, status from wow.admin_job "
        "where status in ('pending','running')")).fetchall())
PY
```

### 應用埠綁 `0.0.0.0`

見第 1 節。外網 `<gateway-host>` 直接連 `<server-lan-ip>:3000` / `:8000`。
若為了「只看得到 nginx」而改綁 loopback，外網會整站斷線。

### `.env` 位置敏感

pydantic 從 CWD 讀 `.env`。任何直接執行 Python 的動作都要先
`cd /home/student/houseisgood/wow_site`，否則會讀不到設定。

### nginx

本機 nginx 只服務內網 `wow.idv.tw`。設定在
`/etc/nginx/sites-available/wow`（`sites-enabled/wow` 為 symlink）。

```bash
sudo nginx -t && sudo systemctl reload nginx
```

`location /` 目前保留 dev 版的 WebSocket upgrade 標頭，跑 `next start` 也能用，
暫時不需要清理。

---

## 10. 故障排除

| 症狀 | 檢查 | 常見原因 |
|---|---|---|
| `wow-frontend` 一直 restart | `journalctl -u wow-frontend -n 50` | 沒 build（缺 `.next/`）、node 路徑失效、port 3000 被佔用 |
| `wow-backend` 一直 restart | `journalctl -u wow-backend -n 50` | 讀不到 `.env`（CWD 錯）、DB 連不上、port 8000 被佔用 |
| `wow-worker` 一直 restart | `journalctl -u wow-worker -n 50` | `ADMIN_JOB_WORKER_ENABLED` 不是 `true`（會 exit 2，此時**不會**重啟） |
| 外網 502、內網正常 | `ss -lntp \| grep -E ':(3000\|8000) '` | 應用沒綁 `0.0.0.0`、應用掛掉 |
| 內網 502、外網正常 | `sudo nginx -t`、`curl 127.0.0.1:3000` | nginx upstream 錯、應用只綁了非 loopback 介面 |
| 後台 migration 版本顯示落後 | 重啟 backend | `alembic_head()` 有 `@lru_cache` |
| 任務一直 `pending` | 第 5 節的心跳查詢、後台「worker 在線」 | worker 沒開、`runner` 不符（`server` vs `windows`） |
| 上傳房東照片卡住 | `ps -eo pid,ppid,cmd \| grep nsfw_daemon` | nsfw daemon 沒起來（重啟 backend 會重新 warmup） |
| 備份任務失敗 | 後台 `log_tail` | 磁碟不足、`pg_dump` 版本低於伺服器、DB 連線失敗（`.env` 的 `DATABASE_URL`） |

查 port 佔用與誰在聽：

```bash
sudo ss -lntp | grep -E ':(3000|8000|80|443) '
```

---

## 11. 待辦（尚未建立）

- **備份離機副本**：目前 dump 只留在本機 `data/backups/`，整台機器或磁碟壞掉
  就一起沒有。圖片已有離機副本（AWS S3 `wow-backup-images`，東京），dump 則
  還要另外處理（例如同步到同一個 bucket 的另一個前綴），並處理金鑰與失敗告警。
- `app.listing_inference_listing_id_seq` 停在 `(1,false)`，未指定 id 的 INSERT 會撞主鍵。
- 管理員密碼需更換。
- OpenNSFW2 尚未 ONNX 化，`.venv-nsfw` 仍是獨立環境。

---

## 相關文件

- [`wow_site/deploy/systemd/README.md`](../../wow_site/deploy/systemd/README.md)：unit 內容與一次性切換步驟
- [`docs/design/admin.md`](../design/admin.md)：worker 與任務系統設計
- [`wow_site/README.md`](../../wow_site/README.md)：開發環境安裝與啟動
