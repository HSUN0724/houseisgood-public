#!/usr/bin/env bash
# 壓力測試入口。所有情境都會同時啟動伺服器端監控。
#
#   ./run.sh smoke              # 低風險驗證 payload（不需要 CONFIRM）
#   CONFIRM=1 ./run.sh load     # 容量基準（預設 10 RPS）
#   CONFIRM=1 ./run.sh stress   # 找斷點（10 RPS 起，最高 30 RPS）
#   CONFIRM=1 ./run.sh soak     # 長時間（預設 5 RPS、30 分鐘）
#   CONFIRM=1 ./run.sh frontend # 前端 HTML TTFB（nginx 入口）
#
# 可用環境變數覆寫：
#   BASE_URL / FRONTEND_URL / TARGET_RPS / MAX_VUS / DURATION / K6_BIN
set -uo pipefail

cd "$(dirname "$0")"

MODE=${1:-}
K6_BIN=${K6_BIN:-/tmp/opencode/bin/k6}
if ! command -v "$K6_BIN" >/dev/null 2>&1; then
  K6_BIN=$(command -v k6 || true)
fi
if [ -z "$K6_BIN" ] || [ ! -x "$K6_BIN" ]; then
  echo "找不到 k6；請設定 K6_BIN 或安裝 k6。" >&2
  exit 1
fi

case "$MODE" in
  smoke)
    SCRIPT=k6/scenarios/smoke.js
    TARGET_RPS=${TARGET_RPS:-5}
    ;;
  load)
    SCRIPT=k6/scenarios/api-mix.js
    TARGET_RPS=${TARGET_RPS:-10}
    MAX_VUS=${MAX_VUS:-60}
    ;;
  stress)
    SCRIPT=k6/scenarios/stress.js
    TARGET_RPS=${TARGET_RPS:-10}
    MAX_VUS=${MAX_VUS:-200}
    ;;
  soak)
    SCRIPT=k6/scenarios/soak.js
    TARGET_RPS=${TARGET_RPS:-5}
    MAX_VUS=${MAX_VUS:-40}
    DURATION=${DURATION:-30m}
    ;;
  frontend)
    SCRIPT=k6/scenarios/frontend.js
    TARGET_RPS=${TARGET_RPS:-2}
    DURATION=${DURATION:-5m}
    ;;
  *)
    echo "用法：$0 {smoke|load|stress|soak|frontend}" >&2
    exit 2
    ;;
esac

export TARGET_RPS MAX_VUS DURATION
BASE_URL=${BASE_URL:-http://172.16.0.10:8000}
FRONTEND_URL=${FRONTEND_URL:-https://wow.idv.tw}
export BASE_URL FRONTEND_URL

if [ "$MODE" != "smoke" ] && [ "${CONFIRM:-}" != "1" ]; then
  echo "MODE=$MODE 會對正式站加壓。確認已取得同意後，用 CONFIRM=1 $0 $MODE 執行。" >&2
  exit 3
fi

SSH_HOST=${SSH_HOST:-student@172.16.0.10}

echo "== 前置檢查 =="
if [ "$MODE" = "frontend" ]; then
  CHECK_URL="$FRONTEND_URL/"
else
  CHECK_URL="$BASE_URL/api/health"
fi
code=$(curl -sS -o /dev/null -m 10 -w '%{http_code}' "$CHECK_URL" || echo 000)
echo "health $CHECK_URL -> $code"
if [ "$code" != "200" ]; then
  echo "服務不是 200，停止。" >&2
  exit 4
fi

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
MON=results/monitor-$MODE-$STAMP.csv
K6JSON=results/k6-$MODE-$STAMP.json
SUMMARY=results/summary-$MODE-$STAMP.json
LOG=results/k6-$MODE-$STAMP.log

echo "== 開始 =="
echo "mode=$MODE target_rps=$TARGET_RPS max_vus=${MAX_VUS:-n/a} duration=${DURATION:-staged}"
echo "base=$BASE_URL frontend=$FRONTEND_URL"
echo "monitor -> $MON"

./monitor/sample.sh > "$MON" 2> "$MON.err" &
MON_PID=$!
trap 'kill "$MON_PID" 2>/dev/null || true; wait "$MON_PID" 2>/dev/null || true' EXIT

"$K6_BIN" run \
  --out json="$K6JSON" \
  --summary-export "$SUMMARY" \
  --summary-trend-stats 'avg,min,med,max,p(90),p(95),p(99)' \
  -e BASE_URL="$BASE_URL" \
  -e FRONTEND_URL="$FRONTEND_URL" \
  -e TARGET_RPS="$TARGET_RPS" \
  -e MAX_VUS="${MAX_VUS:-80}" \
  -e DURATION="${DURATION:-30m}" \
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
