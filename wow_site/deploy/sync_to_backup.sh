#!/usr/bin/env bash
# 把正式站的 wow 資料庫同步到 AWS 備用站（backup.wow.idv.tw）。
#
# 在正式站（server.wow.idv.tw）以 student 身分執行：
#   ./deploy/sync_to_backup.sh
#
# 做的事：
#   1. 正式站 pg_dump -Fc
#   2. scp 到備用站
#   3. 備用站停服務 → drop/create DB → pg_restore → 停用所有排程 → 起服務
#   4. 兩邊比對筆數
#
# 不會動到備用站的 .env；DB 角色名固定為 student、資料庫名固定為 wow。
# 圖片不在這支腳本的範圍（見 docs/ops/backup-site.md 的圖片同步章節）。
#
# 連線預設走網域：備用站沒有固定 IP（EIP 已釋放），重建後 IP 會變，
# 用網域才不用每次改這支腳本。DNS 還沒改好時用 BACKUP_HOST=ubuntu@<IP> 覆寫。

set -euo pipefail

BACKUP_HOST="${BACKUP_HOST:-ubuntu@backup.wow.idv.tw}"
BACKUP_KEY="${BACKUP_KEY:-$HOME/.ssh/wow_backup_ed25519}"
DUMP="/tmp/wow-sync-$(date +%Y%m%d-%H%M).dump"

log() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
die() { printf '[%s] 失敗：%s\n' "$(date +%H:%M:%S)" "$*" >&2; exit 1; }

[[ -f "$BACKUP_KEY" ]] || die "找不到 SSH 金鑰：$BACKUP_KEY"

log "1/4 正式站 pg_dump"
sudo -u postgres pg_dump -Fc -d wow -f "$DUMP"
ls -lh "$DUMP"

log "2/4 傳送到備用站（$BACKUP_HOST）"
scp -i "$BACKUP_KEY" -o StrictHostKeyChecking=accept-new "$DUMP" \
  "$BACKUP_HOST:/tmp/wow-sync.dump"

log "3/4 備用站還原"
ssh -i "$BACKUP_KEY" "$BACKUP_HOST" 'bash -s' <<'REMOTE'
set -euo pipefail

echo "  停止服務"
sudo systemctl stop wow-backend wow-frontend wow-worker

echo "  重建資料庫"
sudo -u postgres dropdb --if-exists wow
sudo -u postgres createdb -O student wow

echo "  還原"
sudo -u postgres pg_restore -d wow --exit-on-error --jobs 2 /tmp/wow-sync.dump

# 備用站絕對不能跑任何排程：
# - job_key=8（DEV→PROD 同步）會 TRUNCATE 全站資料表。
# - job_key=7（資料庫備份）每份 dump 115 MB，在備用站只是浪費磁碟。
echo "  停用所有排程"
sudo -u postgres psql -d wow -qc \
  "update wow.admin_job_schedule set enabled = false, next_run_at = null"

echo "  啟動服務"
sudo systemctl start wow-backend wow-frontend wow-worker

echo "  清除暫存 dump"
sudo rm -f /tmp/wow-sync.dump

echo "  備用站筆數：$(sudo -u postgres psql -d wow -Atc 'select count(*) from wow.place')"
REMOTE

log "4/4 比對筆數"
PROD_COUNT=$(sudo -u postgres psql -d wow -Atc 'select count(*) from wow.place')
BACKUP_COUNT=$(ssh -i "$BACKUP_KEY" "$BACKUP_HOST" \
  "sudo -u postgres psql -d wow -Atc 'select count(*) from wow.place'" | tr -d '[:space:]')
log "wow.place：正式站 $PROD_COUNT／備用站 $BACKUP_COUNT"
[[ "$PROD_COUNT" == "$BACKUP_COUNT" ]] || die "筆數不一致，請檢查備用站 log"

rm -f "$DUMP" 2>/dev/null || sudo rm -f "$DUMP"
log "完成。備用站：https://backup.wow.idv.tw"
