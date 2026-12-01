# systemd 服務設定

`server.wow.idv.tw`（`<server-lan-ip>`）上跑的三個常駐程序。原本用 tmux 手動啟動，
改成 systemd 管理後可自動重啟、重開機自動恢復，log 統一進 journald。

> **現況**：正式站已完成切換（2026-11-04），三個 unit 都是 `active` + `enabled`。
> 本文件保留安裝與一次性切換步驟，供換機器或回滾時參考。
> 日常部署、驗證、故障排除請看 [`docs/ops/deployment.md`](../../../docs/ops/deployment.md)。

| Unit | 程序 | 埠 |
|---|---|---|
| `wow-backend` | `uvicorn backend.main:app` | 8000 |
| `wow-frontend` | `next start` | 3000 |
| `wow-worker` | `scripts.admin_job_worker` | — |

> 兩個應用埠都必須綁 `0.0.0.0`：外網由 `<gateway-host>`（`<gateway-ip>`）
> **直接**連 `<server-lan-ip>:3000` / `:8000`，不經過本機 nginx。
> 本機 nginx（`wow.idv.tw`）是內網入口，upstream 才是 `127.0.0.1`。

## 安裝

```bash
cd ~/houseisgood/wow_site
sudo cp deploy/systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload
systemd-analyze verify wow-backend.service wow-frontend.service wow-worker.service
```

先只 `daemon-reload`、不要啟動，確認 tmux 的舊程序還在跑。

## 切換

由影響最小的開始，每個階段都先關掉對應的 tmux pane。

```bash
# 1) worker —— 先確認沒有執行中的任務
psql "$DATABASE_URL" -c "select job_id, status from wow.admin_job where status in ('pending','running')"
tmux kill-pane -t 'wow site:1.2'
sudo systemctl enable --now wow-worker
journalctl -u wow-worker -n 10 --no-pager

# 2) backend
tmux kill-pane -t 'wow site:1.0'
sudo systemctl enable --now wow-backend
curl -s -o /dev/null -w "%{http_code}\n" http://<server-lan-ip>:8000/api/meta
curl -s -o /dev/null -w "%{http_code}\n" https://wow.idv.tw/api/meta

# 3) frontend
tmux kill-pane -t 'wow site:1.1'
sudo systemctl enable --now wow-frontend
curl -s -o /dev/null -w "%{http_code}\n" http://<server-lan-ip>:3000/
curl -s -o /dev/null -w "%{http_code}\n" https://wow.idv.tw/

# 4) 收尾
tmux kill-session -t 'wow site'
```

## 回滾

```bash
sudo systemctl disable --now wow-backend wow-frontend wow-worker
cd ~/houseisgood/wow_site
tmux new -s 'wow site'
# window 1 開三個 pane，回到原本的指令：
#   uv run uvicorn backend.main:app --host 0.0.0.0
#   (cd frontend && npm exec next start -H 0.0.0.0)
#   uv run python -m scripts.admin_job_worker
```

## 維護注意事項

- **升級 node 要改 `wow-frontend.service`**：`ExecStart` 寫死了
  `/home/student/.nvm/versions/node/v24.22.1/bin/node`。這台機器只有 nvm 的 node，
  `/usr/bin/node` 不存在，且 systemd 不載入 `.bashrc`。
  改完 `sudo systemctl daemon-reload && sudo systemctl restart wow-frontend`。
- **重啟 worker 會中斷執行中的任務**：收到 SIGTERM 後最多等 `TimeoutStopSec=300`
  秒，超過就 SIGKILL，該筆任務在 `wow.admin_job` 會記為 failed。
- **前端改版要重新 build**：`cd frontend && npm ci && npm run build` 後
  `sudo systemctl restart wow-frontend`。
- **`.env` 由 pydantic 從 CWD 讀取**，不是 systemd 的 `EnvironmentFile`；
  所以 `WorkingDirectory` 必須是 `wow_site/`。
- `scripts/nsfw_daemon.py` **不在**這三個 unit 內，仍由後端第一次需要時自動拉起
  （`ppid=1` 的孤兒程序，重開機後要等第一次上傳房東照片才會重啟）。
