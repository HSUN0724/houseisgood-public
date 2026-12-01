#!/usr/bin/env python3
"""多 worker 壓測的伺服器端取樣（只算 transient unit 的 cgroup）。

輸出欄位與 `remote.py` 相同，`backend_*` 只代表測試實例，不會把正式站
（8000）一起加總。由壓測機透過 ssh 餵入 stdin：

  UNIT=wow-backend-mw APP_NAME=wow-backend-test python3 -u mw_remote.py
"""
import os
import subprocess
import time

INTERVAL = float(os.environ.get("SAMPLE_INTERVAL", "5"))
UNIT = os.environ.get("UNIT", "wow-backend-mw")
APP_NAME = os.environ.get("APP_NAME", "wow-backend-test")
CGROUP = f"/sys/fs/cgroup/system.slice/{UNIT}.service"
CLK_TCK = os.sysconf("SC_CLK_TCK")


def read_text(path):
    try:
        with open(path) as handle:
            return handle.read().strip()
    except OSError:
        return ""


def read_cpu():
    parts = open("/proc/stat").readline().split()
    values = [int(value) for value in parts[1:]]
    return sum(values), values[3] + values[4]


def read_mem_available():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 0


def find_processes(needle):
    found = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        pid = int(name)
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as handle:
                cmdline = handle.read().decode("utf-8", "replace").replace("\x00", " ")
        except OSError:
            continue
        if needle not in cmdline:
            continue
        try:
            with open(f"/proc/{pid}/stat") as handle:
                raw = handle.read()
            fields = raw[raw.rfind(")") + 2 :].split()
            utime, stime = int(fields[11]), int(fields[12])
            with open(f"/proc/{pid}/status") as handle:
                rss = 0
                for line in handle:
                    if line.startswith("VmRSS:"):
                        rss = int(line.split()[1])
                        break
        except (OSError, ValueError, IndexError):
            continue
        found[pid] = (rss, utime + stime)
    return found


def cpu_delta(prev, curr):
    total = 0
    for pid, (_, ticks) in curr.items():
        total += max(0, ticks - prev.get(pid, (0, ticks))[1])
    return total


def cgroup_pids():
    return [int(pid) for pid in read_text(CGROUP + "/cgroup.procs").split()]


def cgroup_rss_mb():
    total = 0
    for pid in cgroup_pids():
        for line in read_text(f"/proc/{pid}/status").splitlines():
            if line.startswith("VmRSS:"):
                total += int(line.split()[1])
                break
    return total // 1024


def cgroup_cpu_usec():
    for line in read_text(CGROUP + "/cpu.stat").splitlines():
        if line.startswith("usage_usec"):
            return int(line.split()[1])
    return 0


def cgroup_workers():
    """worker process 數量（uvicorn 的 parent 不算）。"""
    return max(0, len(cgroup_pids()) - 1)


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
    prev_backend = cgroup_cpu_usec()
    prev_frontend = None
    prev_pg = None

    print(
        "epoch,load1,cpu_busy_pct,cpu_iowait_pct,mem_avail_mb,"
        "backend_rss_mb,backend_cpu_pct,frontend_rss_mb,frontend_cpu_pct,"
        "pg_cpu_pct,pg_total,pg_active,pg_idle,pg_waiting,pg_longest_active_s,"
        "backend_workers,backend_conn",
        flush=True,
    )

    while True:
        time.sleep(INTERVAL)

        total, idle = read_cpu()
        delta_total = max(total - prev_total, 1)
        busy = 100.0 * (delta_total - (idle - prev_idle)) / delta_total
        prev_total, prev_idle = total, idle

        frontend = find_processes("next")
        pg_procs = find_processes("postgres:")

        if prev_frontend is None:
            frontend_cpu = pg_cpu = 0.0
        else:
            frontend_cpu = 100.0 * cpu_delta(prev_frontend, frontend) / (INTERVAL * CLK_TCK)
            pg_cpu = 100.0 * cpu_delta(prev_pg, pg_procs) / (INTERVAL * CLK_TCK)
        prev_frontend, prev_pg = frontend, pg_procs

        backend_rss = cgroup_rss_mb()
        backend_cpu_usec = cgroup_cpu_usec()
        backend_cpu = (
            100.0 * (backend_cpu_usec - prev_backend) / (INTERVAL * 1_000_000)
            if prev_backend
            else 0.0
        )
        prev_backend = backend_cpu_usec

        row = psql(
            "select count(*), "
            "count(*) filter (where state='active'), "
            "count(*) filter (where state='idle'), "
            "count(*) filter (where state='active' and wait_event_type is not null), "
            "coalesce(round(max(extract(epoch from (now()-query_start))) "
            "filter (where state='active')), 0), "
            f"count(*) filter (where application_name='{APP_NAME}') "
            "from pg_stat_activity where datname='wow'"
        )
        parts = (row or "0|0|0|0|0|0").split("|")
        pg = [int(float(part)) if part else 0 for part in parts]

        print(
            f"{int(time.time())},{read_text('/proc/loadavg').split()[0]},"
            f"{busy:.1f},0.0,{read_mem_available()},"
            f"{backend_rss},{backend_cpu:.1f},"
            f"{sum(v[0] for v in frontend.values()) // 1024},{frontend_cpu:.1f},"
            f"{pg_cpu:.1f},{pg[0]},{pg[1]},{pg[2]},{pg[3]},{pg[4]},"
            f"{cgroup_workers()},{pg[5]}",
            flush=True,
        )


if __name__ == "__main__":
    main()
