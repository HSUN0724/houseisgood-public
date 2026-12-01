#!/usr/bin/env bash
# 多 worker 容量測試：在正式站機器上另起一個 transient uvicorn（預設 8100），
# 用 cgroup 取樣，跑完自動停掉，不會動到 PROD 的 8000。
#
#   CONFIRM=1 WORKERS=1 ./run-mw.sh load      # 基線
#   CONFIRM=1 WORKERS=4 ./run-mw.sh load      # 4 workers
#   CONFIRM=1 WORKERS=4 ./run-mw.sh stress    # 找新斷點
#
# 可用環境變數：WORKERS / PORT / TARGET_RPS / MAX_VUS / DURATION /
#               BASE_URL / SSH_HOST / APP_DIR / K6_BIN / UNIT / APP_NAME
set -uo pipefail
cd "$(dirname "$0")"

MODE=${1:-}
WORKERS=${WORKERS:-4}
PORT=${PORT:-8100}
TARGET_RPS=${TARGET_RPS:-10}
MAX_VUS=${MAX_VUS:-200}
DURATION=${DURATION:-30m}
BASE_URL=${BASE_URL:-http://server.wow.idv.tw:$PORT}
SSH_HOST=${SSH_HOST:-student@server.wow.idv.tw}
APP_DIR=${APP_DIR:-/home/student/houseisgood/wow_site}
UNIT=${UNIT:-wow-backend-mw}
APP_NAME=${APP_NAME:-wow-backend-test}
K6_BIN=${K6_BIN:-/tmp/opencode/bin/k6}

if ! command -v "$K6_BIN" >/dev/null 2>&1; then
  K6_BIN=$(command -v k6 || true)
fi
if [ -z "$K6_BIN" ] || [ ! -x "$K6_BIN" ]; then
  echo "找不到 k6；請設定 K6_BIN 或安裝 k6。" >&2
  exit 1
fi

case "$MODE" in
  smoke) SCRIPT=k6/scenarios/smoke.js ;;
  load) SCRIPT=k6/scenarios/api-mix.js ;;
  stress) SCRIPT=k6/scenarios/stress.js ;;
  soak) SCRIPT=k6/scenarios/soak.js ;;
  *) echo "用法：WORKERS=4 $0 {smoke|load|stress|soak}" >&2; exit 2 ;;
esac
export TARGET_RPS MAX_VUS DURATION

if [ "$MODE" != "smoke" ] && [ "${CONFIRM:-}" != "1" ]; then
  echo "MODE=$MODE 會對測試實例加壓。確認後用 CONFIRM=1 $0 $MODE 執行。" >&2
  exit 3
fi

echo "== 前置檢查 =="
load=$(ssh -o BatchMode=yes -o ConnectTimeout=5 "$SSH_HOST" "cut -d' ' -f1 /proc/loadavg" 2>/dev/null || echo "?")
echo "server load1 = $load"
if [ "$load" != "?" ] && awk -v l="$load" 'BEGIN{exit !(l > 3.5)}'; then
  echo "伺服器負載偏高（load1=$load），停止。若確定要跑請設 FORCE=1。" >&2
  [ "${FORCE:-}" = "1" ] || exit 5
fi

pending=$(ssh -o BatchMode=yes -o ConnectTimeout=5 "$SSH_HOST" \
  "sudo -u postgres psql -d wow -tAc \"select count(*) from wow.admin_job where status in ('pending','running')\"" 2>/dev/null || echo "?")
echo "執行中的背景任務 = $pending"
if [ "$pending" != "?" ] && [ "$pending" != "0" ]; then
  echo "有背景任務在跑，避免混入雜訊；請等它結束或設 FORCE=1。" >&2
  [ "${FORCE:-}" = "1" ] || exit 6
fi

STAMP=$(date +%Y%m%d-%H%M%S)
mkdir -p results
MON=results/monitor-mw${WORKERS}-$MODE-$STAMP.csv
K6JSON=results/k6-mw${WORKERS}-$MODE-$STAMP.json
SUMMARY=results/summary-mw${WORKERS}-$MODE-$STAMP.json
LOG=results/k6-mw${WORKERS}-$MODE-$STAMP.log

echo "== 啟動測試實例：$WORKERS workers, port $PORT =="
ssh -o BatchMode=yes "$SSH_HOST" "
  sudo systemctl stop $UNIT 2>/dev/null || true
  sudo systemctl reset-failed $UNIT 2>/dev/null || true
  sudo systemd-run --unit=$UNIT --uid=student --gid=student \
    --working-directory=$APP_DIR \
    --setenv=HOME=/home/student \
    --setenv=PYTHONUNBUFFERED=1 \
    --setenv=PGAPPNAME=$APP_NAME \
    $APP_DIR/.venv/bin/uvicorn backend.main:app \
      --host 0.0.0.0 --port $PORT --workers $WORKERS
" || exit 7

code=000
for _ in $(seq 1 60); do
  code=$(curl -sS -o /dev/null -m 2 -w '%{http_code}' "$BASE_URL/api/health" 2>/dev/null || echo 000)
  [ "$code" = "200" ] && break
  sleep 2
done
echo "health $BASE_URL/api/health -> $code"
if [ "$code" != "200" ]; then
  echo "測試實例沒有起來，停止。" >&2
  ssh -o BatchMode=yes "$SSH_HOST" "sudo systemctl stop $UNIT" 2>/dev/null || true
  exit 8
fi

cleanup() {
  kill "$MON_PID" 2>/dev/null || true
  wait "$MON_PID" 2>/dev/null || true
  ssh -o BatchMode=yes "$SSH_HOST" "sudo systemctl stop $UNIT" 2>/dev/null || true
}
trap cleanup EXIT

echo "== 開始 =="
echo "mode=$MODE workers=$WORKERS target_rps=$TARGET_RPS max_vus=$MAX_VUS duration=$DURATION"
echo "base=$BASE_URL"
echo "monitor -> $MON"

ssh -o BatchMode=yes -o ServerAliveInterval=10 -o ServerAliveCountMax=3 \
  "$SSH_HOST" "UNIT=$UNIT APP_NAME=$APP_NAME SAMPLE_INTERVAL=5 python3 -u -" \
  < monitor/mw_remote.py > "$MON" 2> "$MON.err" &
MON_PID=$!

"$K6_BIN" run \
  --out json="$K6JSON" \
  --summary-export "$SUMMARY" \
  --summary-trend-stats 'avg,min,med,max,p(90),p(95),p(99)' \
  -e BASE_URL="$BASE_URL" \
  -e TARGET_RPS="$TARGET_RPS" \
  -e MAX_VUS="$MAX_VUS" \
  -e DURATION="$DURATION" \
  "$SCRIPT" 2>&1 | tee "$LOG"
RC=${PIPESTATUS[0]}

echo "== 結束 rc=$RC =="
echo "summary: $SUMMARY"
echo "raw:     $K6JSON"
echo "log:     $LOG"
echo "monitor: $MON"
if [ -s "$MON.err" ]; then
  echo "monitor stderr:"; cat "$MON.err" >&2
fi

exit "$RC"
