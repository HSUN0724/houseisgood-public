#!/usr/bin/env python3
"""把 k6 JSON 與 monitor CSV 整理成可讀的摘要。

用法：
  python3 analysis/summarize.py results/k6-load-...json results/monitor-load-...csv

k6 的 JSON 是 NDJSON；這裡只取 http_req_duration 的 Point，
依 30 秒桶輸出 RPS、各端點 p95，並印出 monitor 的資源統計。
"""
import collections
import csv
import datetime
import glob
import json
import statistics
import sys


def bucket_key(t: datetime.datetime) -> str:
    suffix = "00" if t.second < 30 else "30"
    return t.strftime("%H:%M") + ":" + suffix


def pct(values, p):
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * p))]


def summarize_k6(path: str):
    buckets = collections.defaultdict(lambda: collections.defaultdict(list))
    for line in open(path, encoding="utf-8"):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("type") != "Point" or row.get("metric") != "http_req_duration":
            continue
        data = row["data"]
        t = datetime.datetime.fromisoformat(data["time"])
        kind = data["tags"].get("kind", "?")
        buckets[bucket_key(t)][kind].append(data["value"])

    print("time      rps   all_p95  search   near    map    rank  listing  median")
    for key in sorted(buckets):
        kinds = buckets[key]
        all_values = [v for values in kinds.values() for v in values]
        print(
            f"{key} {len(all_values) / 30:6.1f} {pct(all_values, .95):8.0f} "
            f"{pct(kinds.get('search', []), .95):7.0f} "
            f"{pct(kinds.get('search_near', []), .95):6.0f} "
            f"{pct(kinds.get('search_map', []), .95):6.0f} "
            f"{pct(kinds.get('search_rank', []), .95):6.0f} "
            f"{pct(kinds.get('listing', []), .95):7.0f} "
            f"{pct(kinds.get('rent_median', []), .95):7.0f}"
        )


def summarize_monitor(path: str):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    if not rows:
        print("monitor: 沒有資料")
        return
    columns = [
        "cpu_busy_pct",
        "backend_cpu_pct",
        "pg_cpu_pct",
        "mem_avail_mb",
        "backend_rss_mb",
        "frontend_rss_mb",
        "pg_total",
        "pg_active",
        "load1",
    ]
    print("\nmonitor samples:", len(rows))
    for column in columns:
        if column not in rows[0]:
            continue
        values = [float(r[column]) for r in rows if r.get(column) not in ("", None)]
        if not values:
            continue
        print(
            f"{column:20} min={min(values):8.1f} avg={statistics.mean(values):8.1f} "
            f"p95={pct(values, .95):8.1f} max={max(values):8.1f}"
        )

    print("\nRSS trend (每 5 分鐘):")
    for i in range(0, len(rows), 60):
        row = rows[i]
        when = datetime.datetime.fromtimestamp(int(row["epoch"])).strftime("%H:%M")
        print(
            f"  {when} backend={row['backend_rss_mb']:>5} MB "
            f"frontend={row['frontend_rss_mb']:>5} MB "
            f"avail={row['mem_avail_mb']:>5} MB "
            f"pg_conn={row['pg_total']} load={row['load1']}"
        )


def newest(pattern: str):
    found = sorted(glob.glob(pattern))
    return found[-1] if found else None


if __name__ == "__main__":
    k6_path = sys.argv[1] if len(sys.argv) > 1 else newest("results/k6-*.json")
    monitor_path = sys.argv[2] if len(sys.argv) > 2 else newest("results/monitor-*.csv")
    if not k6_path:
        raise SystemExit("找不到 k6 結果；請先跑 run.sh")
    print("k6:", k6_path)
    summarize_k6(k6_path)
    if monitor_path:
        print("\nmonitor:", monitor_path)
        summarize_monitor(monitor_path)
