"""資料庫備份：`pg_dump` 成 custom 格式，驗證後保留 N 天。

從後台「批次任務」執行（見 `docs/design/admin.md`）。dump 放在
`data/backups/`，目錄 `700`、檔案 `600`；內容含會員個資與 session，
**不可**放進版控、也不對外提供下載。

---
label: 資料庫備份
runner: server
timeout_seconds: 3600
estimated_seconds: 120
default_every_minutes: 1440
danger: false
params:
  - name: keep_days
    label: 保留天數
    type: int
    default: 14
    min: 1
    max: 365
    help: 超過這個天數的 dump 會被刪除（最新一份一律保留）
  - name: dry_run
    label: 只檢查環境不備份
    type: bool
    default: false
    help: 檢查 pg_dump、磁碟空間與保留清單，不實際寫檔
---

用法（在 `wow_site/` 下）：

    python -m scripts.backup_database --dry-run
    python -m scripts.backup_database --keep-days 14

流程：前置檢查 → `pg_dump -Fc` 寫入 `.partial` → `pg_restore --list` 驗證 →
原子改名 → 計算 sha256 → 清理過期檔案。

密碼只透過 `PGPASSWORD` 環境變數傳給 `pg_dump`，不進命令列（`ps` 看不到）。
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config.settings import PROJECT_ROOT, settings
from scripts.batch_params import load_params

BACKUP_DIR = PROJECT_ROOT / "data" / "backups"

#: 檔名時間戳；解析與產生共用同一個格式。
STAMP_FORMAT = "%Y%m%d-%H%M%S"
PREFIX = "wow-"
SUFFIX = ".dump"

#: 空間下限：至少留 512 MiB，或上次 dump 的兩倍，取大者。
MIN_FREE_BYTES = 512 * 1024 * 1024

#: pg_dump 一次輸出的錯誤訊息最多留這麼多字元。
ERROR_TAIL_CHARS = 2000


class BackupError(RuntimeError):
    """備份流程失敗；訊息會直接顯示在後台的 log 尾端。"""


@dataclass(frozen=True)
class DatabaseTarget:
    host: str
    port: int
    user: str
    password: str
    dbname: str

    def describe(self) -> str:
        """給 log 用；**不含密碼**。"""

        return f"{self.user}@{self.host}:{self.port}/{self.dbname}"


def parse_database_url(url: str) -> DatabaseTarget:
    """把 SQLAlchemy 的 `DATABASE_URL` 轉成 pg_dump 需要的連線資訊。

    接受 `postgresql+psycopg://user:pass@host:5432/db` 這種形式；密碼是
    percent-encoded 時會解回原文。缺少資料庫名稱視為設定錯誤。
    """

    parts = urlsplit(url)
    if parts.scheme not in ("postgresql", "postgres", "postgresql+psycopg"):
        raise BackupError(f"DATABASE_URL 不是 PostgreSQL：{parts.scheme or '(空)'}")

    dbname = unquote(parts.path.lstrip("/"))
    if not dbname:
        raise BackupError("DATABASE_URL 缺少資料庫名稱")

    try:
        port = parts.port or 5432
    except ValueError as error:
        raise BackupError(f"DATABASE_URL 的連接埠不合法：{error}") from error

    return DatabaseTarget(
        host=parts.hostname or "localhost",
        port=port,
        user=unquote(parts.username or ""),
        password=unquote(parts.password or ""),
        dbname=dbname,
    )


def dump_filename(now: datetime | None = None) -> str:
    stamp = (now or datetime.now()).strftime(STAMP_FORMAT)
    return f"{PREFIX}{stamp}{SUFFIX}"


def parse_dump_time(path: Path) -> datetime | None:
    """從檔名取回時間；不符命名規則就回 `None`（不列入清理）。"""

    name = path.name
    if not (name.startswith(PREFIX) and name.endswith(SUFFIX)):
        return None
    try:
        return datetime.strptime(name[len(PREFIX) : -len(SUFFIX)], STAMP_FORMAT)
    except ValueError:
        return None


def expired_dumps(
    paths: list[Path], *, keep_days: int, now: datetime | None = None
) -> list[Path]:
    """回傳超過保留天數的 dump；最新的那一份一律不刪。"""

    current = now or datetime.now()
    cutoff = current - timedelta(days=keep_days)
    labelled = [(path, stamp) for path in paths if (stamp := parse_dump_time(path))]
    if not labelled:
        return []
    newest = max(labelled, key=lambda item: item[1])[0]
    return [
        path for path, stamp in sorted(labelled, key=lambda item: item[1])
        if stamp < cutoff and path != newest
    ]


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} GB"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pg_dump_major(version_text: str) -> int | None:
    """從 `pg_dump (PostgreSQL) 18.6 ...` 取出主版本；認不出就回 `None`。"""

    for token in version_text.replace("(", " ").split():
        head = token.split(".")[0]
        if head.isdigit():
            return int(head)
    return None


def build_dump_argv(target: DatabaseTarget, output: Path) -> list[str]:
    """組出 pg_dump 命令；密碼**不會**出現在這裡。"""

    return [
        "pg_dump",
        "--format=custom",
        "--compress=6",
        "--no-owner",
        "--no-privileges",
        "--lock-wait-timeout=30s",
        f"--host={target.host}",
        f"--port={target.port}",
        f"--username={target.user}",
        f"--dbname={target.dbname}",
        f"--file={output}",
    ]


_current_child: subprocess.Popen | None = None


def _install_stop_handler() -> None:
    """後台按取消時（SIGTERM）先收掉 pg_dump 子行程，避免留下半個檔案。"""

    import signal

    def stop(signum: int, _frame: object) -> None:
        child = _current_child
        if child is not None and child.poll() is None:
            child.terminate()
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)


def run_tool(argv: list[str], *, env: dict[str, str], echo: bool = False) -> tuple[int, str]:
    """執行外部程式並收集輸出；SIGTERM 會轉成中止整個備份。"""

    global _current_child
    process = subprocess.Popen(
        argv,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    _current_child = process
    lines: list[str] = []
    try:
        assert process.stdout is not None
        for line in process.stdout:
            lines.append(line)
            if echo:
                print(line.rstrip(), flush=True)
        code = process.wait()
    finally:
        _current_child = None
    return code, "".join(lines)


def _environment() -> dict[str, str]:
    """pg_dump 的環境：密碼只走 `PGPASSWORD`。"""

    env = {**os.environ, "PGCONNECT_TIMEOUT": "10"}
    target = parse_database_url(settings.database_url)
    if target.password:
        env["PGPASSWORD"] = target.password
    else:
        env.pop("PGPASSWORD", None)
    return env


def _tool_version(tool: str) -> str:
    path = shutil.which(tool)
    if path is None:
        raise BackupError(f"找不到 {tool}；請確認伺服器已安裝 PostgreSQL 用戶端工具")
    code, output = run_tool([tool, "--version"], env=dict(os.environ))
    if code != 0:
        raise BackupError(f"{tool} --version 失敗：{output.strip()}")
    return output.strip()


def _server_major(target: DatabaseTarget) -> int | None:
    """連線查伺服器主版本；連不上就回 `None`（交給 pg_dump 報錯）。"""

    try:
        import psycopg
    except ImportError:  # pragma: no cover - 正常環境一定有
        return None

    try:
        with psycopg.connect(
            host=target.host,
            port=target.port,
            user=target.user or None,
            password=target.password or None,
            dbname=target.dbname,
            connect_timeout=10,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("select current_setting('server_version_num')")
                row = cursor.fetchone()
                return int(row[0]) // 10000 if row and row[0] else None
    except Exception:  # noqa: BLE001 - 診斷用途，失敗不影響主流程
        return None


def _check_space(directory: Path) -> None:
    existing = sorted(directory.glob(f"{PREFIX}*{SUFFIX}"))
    reference = max((path.stat().st_size for path in existing), default=0)
    required = max(reference * 2, MIN_FREE_BYTES)
    free = shutil.disk_usage(directory).free
    print(
        f"[backup] 磁碟：可用 {human_size(free)}，需要 {human_size(required)}",
        flush=True,
    )
    if free < required:
        raise BackupError(
            f"磁碟空間不足：可用 {human_size(free)}，需要 {human_size(required)}"
        )


def _verify_dump(path: Path) -> int:
    """用 `pg_restore --list` 確認檔案結構可讀；回傳 TOC 項目數。"""

    code, output = run_tool(["pg_restore", "--list", str(path)], env=dict(os.environ))
    if code != 0:
        raise BackupError("pg_restore --list 驗證失敗：" + output.strip()[-ERROR_TAIL_CHARS:])
    entries = [
        line for line in output.splitlines() if line.strip() and not line.startswith(";")
    ]
    return len(entries)


def _prune(directory: Path, *, keep_days: int) -> list[Path]:
    existing = list(directory.glob(f"{PREFIX}*{SUFFIX}"))
    removed: list[Path] = []
    for path in expired_dumps(existing, keep_days=keep_days):
        path.unlink(missing_ok=True)
        removed.append(path)
    return removed


def main(argv: list[str] | None = None) -> int:
    config = load_params(path=__file__, argv=argv)
    keep_days = int(config["keep_days"])
    dry_run = bool(config["dry_run"])

    _install_stop_handler()

    try:
        target = parse_database_url(settings.database_url)
        print(f"[backup] 目標 {target.describe()}", flush=True)
        print(f"[backup] 目錄 {BACKUP_DIR}", flush=True)

        dump_version = _tool_version("pg_dump")
        _tool_version("pg_restore")
        print(f"[backup] {dump_version}", flush=True)
        client_major = pg_dump_major(dump_version)
        server_major = _server_major(target)
        if server_major is not None and client_major is not None:
            print(f"[backup] 伺服器主版本 {server_major}", flush=True)
            if client_major < server_major:
                raise BackupError(
                    f"pg_dump 主版本 {client_major} 低於伺服器 {server_major}，請升級用戶端工具"
                )

        BACKUP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(BACKUP_DIR, 0o700)
        _check_space(BACKUP_DIR)

        existing = sorted(BACKUP_DIR.glob(f"{PREFIX}*{SUFFIX}"))
        expiring = expired_dumps(existing, keep_days=keep_days)
        print(
            f"[backup] 現有 {len(existing)} 份；保留 {keep_days} 天"
            + (f"，將清除 {len(expiring)} 份" if expiring else ""),
            flush=True,
        )

        if dry_run:
            for path in expiring:
                print(f"[backup] （試跑）會刪除 {path.name}", flush=True)
            print("[backup] 試跑完成，未寫入任何檔案", flush=True)
            return 0

        now = datetime.now()
        final = BACKUP_DIR / dump_filename(now)
        partial = BACKUP_DIR / (final.name + ".partial")
        partial.unlink(missing_ok=True)

        started = time.monotonic()
        try:
            print(f"[backup] 開始傾印 → {final.name}", flush=True)
            code, output = run_tool(
                build_dump_argv(target, partial),
                env=_environment(),
                echo=True,
            )
            if code != 0:
                raise BackupError(
                    f"pg_dump 失敗（exit {code}）："
                    + output.strip()[-ERROR_TAIL_CHARS:]
                )
            if not partial.exists() or partial.stat().st_size == 0:
                raise BackupError("pg_dump 沒有產生檔案")

            entries = _verify_dump(partial)
            if entries == 0:
                raise BackupError("dump 的 TOC 是空的，視為失敗")

            os.chmod(partial, 0o600)
            os.replace(partial, final)
        finally:
            if partial.exists():
                partial.unlink(missing_ok=True)

        elapsed = time.monotonic() - started
        size = final.stat().st_size
        print(f"[backup] 完成 {final.name}", flush=True)
        print(
            f"[backup] 大小 {human_size(size)}、TOC {entries} 項、耗時 {elapsed:.1f} 秒",
            flush=True,
        )
        print(f"[backup] sha256 {sha256_of(final)}", flush=True)

        removed = _prune(BACKUP_DIR, keep_days=keep_days)
        for path in removed:
            print(f"[backup] 已刪除舊檔 {path.name}", flush=True)
        print(f"[backup] 清理完成：刪除 {len(removed)} 份", flush=True)
        return 0

    except BackupError as error:
        print(f"[backup] 失敗：{error}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
