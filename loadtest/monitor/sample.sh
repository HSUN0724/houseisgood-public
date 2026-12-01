#!/usr/bin/env bash
# 從壓測機透過 ssh 執行伺服器端取樣，CSV 輸出到 stdout。
# 用法：./monitor/sample.sh > results/monitor-xxx.csv
set -euo pipefail

HOST=${HOST:-student@172.16.0.10}
INTERVAL=${SAMPLE_INTERVAL:-5}
DIR=$(cd "$(dirname "$0")" && pwd)

exec ssh -o BatchMode=yes -o ServerAliveInterval=10 -o ServerAliveCountMax=3 \
  "$HOST" "SAMPLE_INTERVAL=$INTERVAL python3 -u -" < "$DIR/remote.py"
