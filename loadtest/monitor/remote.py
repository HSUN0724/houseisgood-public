#!/usr/bin/env python3
"""在正式站上取樣系統指標，輸出 CSV 到 stdout。

由 monitor/sample.sh 透過 ssh 執行，不要直接在壓測機上跑。
每 5 秒一行，欄位固定，方便和 k6 的時間軸對齊。
"""
import os
import subprocess
import time

INTERVAL = float(os.environ.get("SAMPLE_INTERVAL", "5"))

CLK_TCK = os.sysconf("SC_CLK_TCK")
PAGE_SIZE_KB = os.sysconf("SC_PAGE_SIZE") // 1024


def read_cpu():
    with open("/proc/stat") as f:
        parts = f.readline().split()
    values = [int(v) for v in parts[1:]]
    # user nice system idle iowait irq softirq steal
    idle = values[3] + values[4]
    total = sum(values)
    return total, idle


def read_mem_available():
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    return 0


def find_processes(needle):
    """回傳 {pid: (rss_kb, cpu_ticks)}。"""
    found = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        pid = int(name)
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmdline = f.read().decode("utf-8", "replace").replace("\x00", " ")
        except OSError:
            continue
        if needle not in cmdline:
            continue
        try:
            with open(f"/proc/{pid}/stat") as f:
                raw = f.read()
            # comm 可能含空白，從最後一個 ')' 之後開始切。
            fields = raw[raw.rfind(")") + 2 :].split()
            utime, stime = int(fields[11]), int(fields[12])
            with open(f"/proc/{pid}/status") as f:
                rss = 0
                for line in f:
                    if line.startswith("VmRSS:"):
                        rss = int(line.split()[1])
                        break
        except (OSError, ValueError, IndexError):
            continue
        found[pid] = (rss, utime + stime)
    return found


def cpu_delta(prev, curr):
    """同一批 pid 的 CPU ticks 增量；新出現的 pid 以 0 起算。"""
    total = 0
    for pid, (_, ticks) in curr.items():
        total += max(0, ticks - prev.get(pid, (0, ticks))[1])
    return total


def psql(sql):
    try:
        out = subprocess.run(
            ["sudo", "-u", "postgres", "psql", "-d", "wow", "-tAc", sql],
            capture_output=True,
            text=True,
            timeout=4,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def main():
    prev_total, prev_idle = read_cpu()
    prev_backend = None
    prev_frontend = None
    prev_pg = None

    print(
        "epoch,load1,cpu_busy_pct,cpu_iowait_pct,mem_avail_mb,"
        "backend_rss_mb,backend_cpu_pct,frontend_rss_mb,frontend_cpu_pct,"
        "pg_cpu_pct,pg_total,pg_active,pg_idle,pg_waiting,pg_longest_active_s",
        flush=True,
    )

    while True:
        time.sleep(INTERVAL)

        total, idle = read_cpu()
        delta_total = max(total - prev_total, 1)
        busy = 100.0 * (delta_total - (idle - prev_idle)) / delta_total
        prev_total, prev_idle = total, idle

        backend = find_processes("uvicorn backend.main:app")
        frontend = find_processes("next")
        pg_procs = find_processes("postgres:")

        if prev_backend is None:
            backend_cpu = frontend_cpu = pg_cpu = 0.0
        else:
            backend_cpu = 100.0 * cpu_delta(prev_backend, backend) / (INTERVAL * CLK_TCK)
            frontend_cpu = 100.0 * cpu_delta(prev_frontend, frontend) / (INTERVAL * CLK_TCK)
            pg_cpu = 100.0 * cpu_delta(prev_pg, pg_procs) / (INTERVAL * CLK_TCK)
        prev_backend, prev_frontend, prev_pg = backend, frontend, pg_procs

        backend_rss = sum(v[0] for v in backend.values()) // 1024
        frontend_rss = sum(v[0] for v in frontend.values()) // 1024

        load1 = open("/proc/loadavg").read().split()[0]
        mem_avail = read_mem_available()

        row = psql(
            "select count(*), "
            "count(*) filter (where state='active'), "
            "count(*) filter (where state='idle'), "
            "count(*) filter (where state='active' and wait_event_type is not null), "
            "coalesce(round(max(extract(epoch from (now()-query_start))) "
            "filter (where state='active')), 0) "
            "from pg_stat_activity where datname='wow'"
        )
        parts = (row or "0|0|0|0|0").split("|")
        pg = [int(float(p)) if p else 0 for p in parts]

        print(
            f"{int(time.time())},{load1},{busy:.1f},0.0,{mem_avail},"
            f"{backend_rss},{backend_cpu:.1f},{frontend_rss},{frontend_cpu:.1f},"
            f"{pg_cpu:.1f},{pg[0]},{pg[1]},{pg[2]},{pg[3]},{pg[4]}",
            flush=True,
        )


if __name__ == "__main__":
    main()
