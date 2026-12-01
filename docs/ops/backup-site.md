# 備用站維運手冊（AWS 冷備）

`https://backup.wow.idv.tw` 是正式站 `wow.idv.tw` 的**冷備**（平時不存在、需要時重建）。
這份文件記錄它的組成、重建、關站、資料更新、切換與故障排除。
正式站的日常維運請看 [`deployment.md`](./deployment.md)。

---

## 0. 目前狀態（2026-11-20）

**站台已拆除，只留 AMI 與 S3 圖片。**

| 項目 | 狀態 |
|---|---|
| EC2 執行個體 | **已終止**（`i-xxxxxxxxxxxxxxxxx` 已消失） |
| 根磁區 40 GB gp3 | **已刪除**（`vol-xxxxxxxxxxxxxxxxx`） |
| **AMI** | `ami-xxxxxxxxxxxxxxxxx`（`wow-backup-2026-11-20`）← **唯一的重建來源** |
| Snapshot | `snap-05f32697e69de14b5`（隨 AMI 建立，實際儲存約 6.2 GB） |
| Elastic IP | **已釋放**（`<elastic-ip>` 不再持有） |
| S3 | `wow-backup-images`：587,105 物件 / 77,698,489,380 bytes（72.4 GiB） |
| Security Group | `sg-xxxxxxxxxxxxxxxxx`（保留） |
| Key Pair | `wow-backup`（保留） |
| 月費 | 約 **US$2.1**（snapshot 0.3 + S3 1.8） |

AMI 內容：

```
Ubuntu 26.04.1 LTS + PostgreSQL 18（DB `wow`：55,011 筆刊登，資料到 2026-11-15）
Python 3.12.16 venv / Node 24.22.1
wow-backend / wow-frontend / wow-worker（三個 unit 都 enabled）
nginx + Let's Encrypt 憑證 backup.wow.idv.tw（**2027-02-07 到期**）
.env 全部設定（S3、detection/landlord 關閉、AUTH_ALLOWED_ORIGINS）
admin_job_schedule 全部停用
```

> ⚠️ **EIP 已釋放，每次重建都會拿到新的對外 IP**（動態 Public IPv4）。
> 重建後一定要改 DNS，見第 5 節。
>
> ⚠️ 憑證 2027-02-07 到期。超過這個時間才重建，要先重簽（`certbot --nginx -d backup.wow.idv.tw`）。

---

## 1. 定位與設計取捨

| 項目 | 決定 | 理由 |
|---|---|---|
| 待命模式 | **拆除**（只留 AMI + S3） | 開機即用每月約 US$5.6，全拆除約 US$2.1 |
| 運算 | 單台 EC2，systemd 跑三個服務 | 與正式站同構，同一份 runbook |
| 資料庫 | 同機 PostgreSQL 18 | 700 MB 規模用 RDS 不划算 |
| 圖片 | 複製到 S3，nginx 代理 `/rental-images/` | 對外 URL 形狀與正式站相同 |
| 資料落差 | 1–2 天（手動同步） | 不做排程同步，少一組會出錯的東西 |
| DNS | 留在自架 BIND／現有 DNS 代管 | 不搬 Route 53 |

**刻意不做**：自建 VPC、ALB、RDS、CloudFront、ECS、Auto Scaling、跨區複寫。

---

## 2. 架構

```
backup.wow.idv.tw ──► <重建後取得的動態 Public IP>
                          │
                    EC2 m7i-flex.large（Ubuntu 26.04，由 ami-xxxxxxxxxxxxxxxxx 開出）
                          │
                    nginx ─┬─ /              → Next.js  127.0.0.1:3000
                           ├─ /api/          → uvicorn  127.0.0.1:8000
                           └─ /rental-images/ → S3（wow-backup-images/rental-images/）
                    PostgreSQL 18（同機）
                    systemd: wow-backend / wow-frontend / wow-worker
```

## 3. 資源清單

| 資源 | 值 |
|---|---|
| Region | `ap-northeast-1`（東京） |
| AWS 帳號 | `<aws-account-id>`，IAM user `wow-deploy`（CLI 需 `--profile wow`） |
| 重建用 AMI | `ami-xxxxxxxxxxxxxxxxx`（`wow-backup-2026-11-20`） |
| 基底 AMI | Ubuntu 26.04.1 LTS（`ami-0db4b9f9a740a4c44`） |
| 機型 | `m7i-flex.large`（2 vCPU / 8 GB / x86_64） |
| 磁碟 | 40 GB gp3（加密；重建時由 AMI 自動建立） |
| 子網 / AZ | `subnet-06fd5803acb039181` / `ap-northeast-1a`（預設 VPC） |
| 固定內網 IP | `172.31.46.155`（重建時指定，保持與舊機相同） |
| Security Group | `sg-xxxxxxxxxxxxxxxxx`：80/443 對 `0.0.0.0/0`，22 只開目前管理 IP |
| Key Pair | `wow-backup`（ed25519，私鑰在本機 `~/.ssh/wow-backup`） |
| S3 | `wow-backup-images`（東京，私有；只開放 `rental-images/*` 匿名 `GetObject`） |
| 程式目錄 | `/home/student/houseisgood`（使用者 `student`，與正式站同路徑） |

> **帳號是 AWS Free plan**：只允許免費清單內的機型，`t4g.large` 會被拒。
> 要換 ARM 或更大機型，得先到 Billing 升級成 paid plan。

### 3.1 DNS

- **對外**：`backup.wow.idv.tw` 需指向**重建後取得的 IP**（每次重建都會變）。
  原本是 CNAME 到 `ec2-x-x-x-x...compute.amazonaws.com`，該主機已終止，
  **現在解析不到任何東西**，要用之前一定要改成 A 記錄。
- **內網**：VM 102 的 BIND（`/etc/bind/zones/wow.idv.tw.zone`）也有 `backup A <IP>`，同樣要改。
- 改完用 `dig backup.wow.idv.tw +short` 與 `dig @<lan-dns-ip> backup.wow.idv.tw +short` 各驗一次。

---

## 4. 與正式站的差異

| 項目 | 正式站 | 備用站 |
|---|---|---|
| `.env` 的 `S3_PUBLIC_URL` | `https://wow.idv.tw` | `https://backup.wow.idv.tw` |
| `.env` 的 `S3_ENDPOINT` | `http://localhost:8333`（SeaweedFS） | `https://s3.ap-northeast-1.amazonaws.com`（未使用） |
| `.env` 的 `S3_ACCESS_KEY_ID` | SeaweedFS 金鑰 | **空**（備用站不寫入物件儲存） |
| `DETECTION_ENABLED` | `true` | **`false`**（省 1–2 GB 記憶體） |
| `LANDLORD_*` | `true` | **`false`**（含 NSFW daemon） |
| `AUTH_ALLOWED_ORIGINS` | `wow.idv.tw` 等 | 只有 `backup.wow.idv.tw` + localhost |
| `frontend/.env.local` 的 `NEXT_PUBLIC_API_URL` | `https://wow.idv.tw` | **空字串**（走同源相對路徑） |
| nginx `/rental-images/` | 代理 SeaweedFS | 代理 S3 |
| `admin_job_schedule` | 有啟用中的排程 | **必須全部停用** |

`next.config.mjs` 的 `images.remotePatterns` 已包含 `backup.wow.idv.tw`（PR #181）。

> **排程為什麼要全停**：`job_key=8`（DEV→PROD 同步）會 `TRUNCATE` 全站；
> `job_key=7`（資料庫備份）每份 dump 115 MB，在備用站只是浪費磁碟。
> `sync_to_backup.sh` 還原後會一次把所有排程停掉。

---

## 5. 重建（拆除狀態 → 服務可用，約 10 分鐘）

### 5.1 從 AMI 開一台新的

```bash
aws ec2 run-instances --profile wow --region ap-northeast-1 \
  --image-id ami-xxxxxxxxxxxxxxxxx \
  --instance-type m7i-flex.large \
  --key-name wow-backup \
  --security-group-ids sg-xxxxxxxxxxxxxxxxx \
  --subnet-id subnet-06fd5803acb039181 \
  --private-ip-address 172.31.46.155 \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=wow-backup},{Key=Project,Value=wow-backup}]' \
  --query 'Instances[0].InstanceId' --output text
```

> 記下輸出的 instance id。磁區 40 GB gp3 會依 AMI 的 block device mapping 自動建立（加密）。

### 5.2 等開機並取得 IP

```bash
ID=<上一步的 instance id>
aws ec2 wait instance-status-ok --profile wow --region ap-northeast-1 --instance-ids "$ID"
aws ec2 describe-instances --profile wow --region ap-northeast-1 --instance-ids "$ID" \
  --query 'Reservations[0].Instances[0].PublicIpAddress' --output text
```

三個 unit 都是 enabled，開機後會自己起來，不用手動 start。

### 5.3 開 SSH（22 埠只開目前的管理 IP）

```bash
MYIP=$(curl -s https://api.ipify.org)

# 先看舊規則，把已失效的 CIDR 撤掉
aws ec2 describe-security-groups --profile wow --region ap-northeast-1 \
  --group-ids sg-xxxxxxxxxxxxxxxxx \
  --query 'SecurityGroups[0].IpPermissions[?FromPort==`22`].IpRanges[].CidrIp' --output json

aws ec2 authorize-security-group-ingress --profile wow --region ap-northeast-1 \
  --group-id sg-xxxxxxxxxxxxxxxxx \
  --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=$MYIP/32,Description=\"admin ssh (dynamic hinet)\"}]"

# 撤掉舊的（把 <舊CIDR> 換成上面查到的）
aws ec2 revoke-security-group-ingress --profile wow --region ap-northeast-1 \
  --group-id sg-xxxxxxxxxxxxxxxxx \
  --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=<舊CIDR>}]"
```

### 5.4 改 DNS

對外與內網 BIND 都改成 5.2 取得的新 IP（見 3.1）。

### 5.5 驗證

```bash
IP=<新 IP>
ssh -i ~/.ssh/wow-backup ubuntu@"$IP" \
  'systemctl is-active wow-backend wow-frontend wow-worker postgresql@18-main nginx; df -h / | tail -1'

# 未切 DNS 前，用 --resolve 直接打 IP
curl -s -o /dev/null -w "%{http_code} %{time_total}s\n" --resolve backup.wow.idv.tw:443:"$IP" https://backup.wow.idv.tw/
curl -s -o /dev/null -w "%{http_code}\n"                       --resolve backup.wow.idv.tw:443:"$IP" https://backup.wow.idv.tw/api/meta

# 搜尋（POST）
curl -s -X POST --resolve backup.wow.idv.tw:443:"$IP" \
  -H 'Content-Type: application/json' -H 'Origin: https://backup.wow.idv.tw' \
  -d '{"districts":["大安區"]}' https://backup.wow.idv.tw/api/search | head -c 200
```

DNS 生效後再跑一次不帶 `--resolve` 的版本。

> 圖片 URL 形狀是 `/rental-images/591/<source_id>/<source_id>_001.jpg`，
> `source_id` **不是** listing id。要從 `GET /api/listings/<id>` 回應的 `images[].url` 取得。
> S3 對不存在的 key 回 **403**（不是 404）。

## 6. 關站（省錢）

### 6.1 暫停（保留磁區，之後 `start-instances` 就能用）

```bash
aws ec2 stop-instances --profile wow --region ap-northeast-1 --instance-ids <ID>
aws ec2 wait instance-stopped --profile wow --region ap-northeast-1 --instance-ids <ID>
```

關機後仍計費：EBS 40 GB（約 US$3.8/月）+ S3（約 US$1.8/月）≈ **US$5.6/月**。
IP 會釋放，下次開機會拿到新的 → **DNS 要再改一次**。

### 6.2 完全拆除（只留 AMI + S3）

**順序不能顛倒：先建 AMI，確認 `available`，才能終止。**

```bash
ID=<instance id>

# 1. 建新的 AMI（實例已停止時 --no-reboot 的資料是一致的）
aws ec2 create-image --profile wow --region ap-northeast-1 \
  --instance-id "$ID" --name "wow-backup-$(date +%Y-%m-%d)" --no-reboot \
  --description "WOW backup site snapshot" \
  --query 'ImageId' --output text

# 2. 等到 available（40 GB 約 5–10 分鐘）
aws ec2 wait image-available --profile wow --region ap-northeast-1 --image-ids <新 AMI>
aws ec2 describe-images --profile wow --region ap-northeast-1 --image-ids <新 AMI> \
  --query 'Images[0].{State:State,Snap:BlockDeviceMappings[0].Ebs.SnapshotId}' --output json

# 3. 終止（root volume 是 DeleteOnTermination=true，會一起刪掉）
aws ec2 terminate-instances --profile wow --region ap-northeast-1 --instance-ids "$ID"

# 4. 刪掉舊 AMI（保留最新一份就好）
aws ec2 deregister-image --profile wow --region ap-northeast-1 --image-id <舊 AMI>
```

拆除後月費 ≈ **US$2.1**（snapshot 0.3 + S3 1.8）。

> 終止不可逆（只能從 AMI 重建）。重建後 IP 一定不同，**DNS 一定要改**。

---

## 7. 更新資料庫（正式站 → 備用站）

在**正式站**執行：

```bash
cd ~/houseisgood/wow_site
./deploy/sync_to_backup.sh
```

腳本做的事：`pg_dump -Fc` → `scp` → 備用站停服務 → `dropdb`/`createdb` →
`pg_restore` → **停用所有排程** → 起服務 → 清掉暫存 dump → 兩邊比對 `wow.place` 筆數。

- 耗時約 1–3 分鐘（dump 673 MB 的資料庫，壓縮後約 115 MB）。
- 還原期間備用站會中斷（服務被停掉），請離峰執行。
- 預設連 `ubuntu@backup.wow.idv.tw`（可用 `BACKUP_HOST=...` 覆寫）。
  所以 **DNS 必須正確**；DNS 還沒改好時，先帶 IP：
  `BACKUP_HOST=ubuntu@<新IP> ./deploy/sync_to_backup.sh`
- 前置條件：正式站的 `student` 有 `~/.ssh/wow_backup_ed25519`，且備用站 SG 的 22 埠
  允許正式站的對外 IP（目前正式站與開發機共用同一個 Hinet IP，若 ISP 換 IP 要同步更新 SG）。

同步後檢查：

```bash
ssh -i ~/.ssh/wow-backup ubuntu@backup.wow.idv.tw \
  'sudo -u postgres psql -d wow -Atc "select count(*), max(upload_date) from lateterm.listing";
   sudo -u postgres psql -d wow -Atc "select job_key, enabled from wow.admin_job_schedule"'
```

## 8. 更新程式碼

備用站沒有 GitHub 金鑰，**不能 `git pull`**。做法是從開發機帶 bundle：

```bash
# 開發機
git bundle create /tmp/repo.bundle main
scp -i ~/.ssh/wow-backup /tmp/repo.bundle ubuntu@backup.wow.idv.tw:/tmp/

# 備用站
ssh -i ~/.ssh/wow-backup ubuntu@backup.wow.idv.tw
sudo -u student bash -lc '
  cd /home/student/houseisgood &&
  git fetch /tmp/repo.bundle main:refs/remotes/bundle/main &&
  git merge --ff-only bundle/main &&
  ~/.local/bin/uv sync --python 3.12 &&
  cd frontend && PATH=$HOME/.nvm/versions/node/v24.22.1/bin:$PATH npm ci && npm run build'
sudo systemctl restart wow-backend wow-frontend
```

> 前端 `npm run build` 前，`frontend/.env.local` 的 `NEXT_PUBLIC_API_URL` 必須是空字串，
> 否則 bundle 會把 `https://wow.idv.tw` 寫死進去。

---

## 9. 圖片同步

備用站 nginx 從 `s3://wow-backup-images/rental-images/` 讀圖，來源是 SeaweedFS 的
`rental-images` bucket。

| 日期 | 結果 |
|---|---|
| 2026-11-09 | 首次全量 480,808 物件 / 62.2 GiB |
| 2026-11-20 | 增量後 587,105 物件 / 72.4 GiB，兩邊 `rclone size` 完全一致 |

在可同時存取兩邊的機器（例如開發機，SeaweedFS 走 Tailscale）執行：

```bash
rclone config create seaweed s3 provider Other \
  endpoint http://localhost:8333 region us-east-1 force_path_style true
rclone config create awsbackup s3 provider AWS region ap-northeast-1

AWS_PROFILE=wow rclone sync seaweed:rental-images awsbackup:wow-backup-images/rental-images \
  --transfers 24 --checkers 32 --s3-upload-concurrency 4 --progress --stats 30s
```

- 首次 62 GiB，上行 40 Mbps 約 3.5 小時，建議隔夜跑；之後只傳差異。
- 長時間傳輸請用 `nohup`（或 tmux），SSH 斷線會中止 rclone。
- 比對兩邊總量（幾分鐘）：

```bash
AWS_PROFILE=wow rclone size awsbackup:wow-backup-images/rental-images --json
rclone size seaweed:rental-images --json     # count / bytes 應完全相同
```

- 驗證單張（`source_id` 從 `GET /api/listings/<id>` 的 `images[].url` 取）：
  `curl -o /dev/null -w "%{http_code}\n" https://backup.wow.idv.tw/rental-images/591/<source_id>/<source_id>_001.jpg`
- `rclone sync` 會把 S3 上多餘的物件刪掉（例如舊的 `rental-images/_healthcheck.txt`）。

---

## 10. 切換演練（把 `wow.idv.tw` 指到備用站）

> ⚠️ 只做得到「人工切換」。`ns.wow.idv.tw` 與正式站同一台機器，主站掛掉時 DNS 也掛，
> 這是目前備援計畫最大的破口。真正要自動切換得把 zone 搬出去（Route 53／Cloudflare）。

1. 重建並確認服務（第 5 節）。
2. 同步最新資料（第 7 節，可選）。
3. 改 `wow.idv.tw` 的 A 記錄 → 備用站目前的 IP（TTL 86400，實際生效看快取）。
4. 驗證：

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://wow.idv.tw/api/meta
```

5. 回復：A 記錄改回 `122.116.122.209`。

**注意**：備用站的憑證只簽 `backup.wow.idv.tw`。若要直接以 `wow.idv.tw` 對外，
必須先在備用站加簽 `wow.idv.tw` 的憑證（`certbot --nginx -d wow.idv.tw`，需 DNS 已切過去）。

iOS App 的 base URL 寫死 `https://wow.idv.tw/api`，所以切換時改的是 `wow.idv.tw` 的 A 記錄，
不是只開 `backup.wow.idv.tw`。

---

## 11. 故障排除

| 症狀 | 檢查 |
|---|---|
| `https://backup.wow.idv.tw` 解析不到 | 站台是否已拆除；DNS 是否還指著舊 IP（每次重建都變） |
| 連不上（有 IP） | 執行個體是否 `running` 且 `status-ok`；SG 80/443 |
| 圖片 403 | S3 沒有該物件（還沒同步）；或 bucket policy 被改掉；或 URL 用了 listing id 而非 `source_id` |
| 圖片 400（next/image） | `next.config.mjs` 的 `remotePatterns` 少了 `backup.wow.idv.tw` |
| 全站資料被清空 | 排程跑了 `job_key=8`：`psql -c "update wow.admin_job_schedule set enabled=false, next_run_at=null"` |
| 磁碟一直變小 | `job_key=7` 資料庫備份被啟用：同上指令停用，再清 `data/backups` |
| 前端叫不到 API（CORS） | `.env` 的 `AUTH_ALLOWED_ORIGINS` 是否含 `https://backup.wow.idv.tw` |
| 登入後立刻掉登入 | `AUTH_COOKIE_SECURE=true` 必須配 HTTPS；用 `http://` 測試會掉 |
| `npm run build` 後 API 打到正式站 | `frontend/.env.local` 的 `NEXT_PUBLIC_API_URL` 不是空的 |
| 地圖空白 | Google Maps key 的 referrer 限制（目前實測 `backup.wow.idv.tw` 可用） |
| SSH 進不去 | SG 的 22 只開目前管理 IP，ISP 換 IP 後要更新（5.3） |
| 憑證過期 | 2027-02-07 到期；重建後 `sudo certbot renew --dry-run` 確認 |

常用指令：

```bash
journalctl -u wow-backend -n 50 --no-pager
journalctl -u wow-worker  -n 50 --no-pager
sudo -u postgres psql -d wow -c "select job_key, enabled, next_run_at from wow.admin_job_schedule"
sudo -u postgres psql -d wow -Atc "select count(*) from wow.place"
sudo -u postgres psql -d wow -Atc "select count(*), max(upload_date) from lateterm.listing"
```

---

## 12. 成本

| 狀態 | 內容 | 約 |
|---|---|---|
| **拆除（目前）** | AMI 的 snapshot + S3 72.4 GiB | **US$2.1/月** |
| 重建後關機 | EBS 40 GB + S3（Public IPv4 停止時不收費） | **US$5.6/月** |
| 開機 | m7i-flex.large US$0.095/小時（每天約 $2.3）+ 對外流量 | 另計 |

---

## 13. 已知限制

- **DNS 與正式站同機**：主站全掛時無法自動切換，只能人工改 DNS（且要先有一台還活著的 DNS）。
- **資料落差 1–2 天**：沒有排程同步，靠手動 `sync_to_backup.sh`。
- **IP 不固定**：EIP 已釋放，每次重建／開機都要改 DNS。
- **不能 `git pull`**：只能用 bundle 帶程式碼。
- **憑證只簽 `backup.wow.idv.tw`**：直接切 `wow.idv.tw` 前要先加簽；2027-02-07 到期。
- **管理員帳號沿用正式站**：`admin@wow.idv.tw` 的密碼在正式站改過就會不同步。
- **一次只保留一份 AMI**：舊的請 `deregister-image` 後再刪 snapshot，否則 snapshot 費用會累積。
