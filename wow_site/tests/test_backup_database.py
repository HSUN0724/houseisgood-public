"""資料庫備份腳本的純函式與流程；不連資料庫、不執行真的 pg_dump。"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import backup_database as backup


def test_parse_database_url_basic():
    target = backup.parse_database_url(
        "postgresql+psycopg://student:P%40ssw0rd@172.16.0.10:5432/wow"
    )
    assert target.host == "172.16.0.10"
    assert target.port == 5432
    assert target.user == "student"
    assert target.password == "P@ssw0rd"
    assert target.dbname == "wow"
    assert "P@ssw0rd" not in target.describe()


def test_parse_database_url_defaults_and_ipv6():
    target = backup.parse_database_url("postgresql://localhost/wow")
    assert (target.host, target.port, target.user, target.password) == (
        "localhost",
        5432,
        "",
        "",
    )
    ipv6 = backup.parse_database_url("postgresql://u:p@[::1]:6543/wow")
    assert ipv6.host == "::1"
    assert ipv6.port == 6543


@pytest.mark.parametrize(
    "url",
    [
        "mysql://user@host/wow",
        "postgresql://user@host",
        "",
    ],
)
def test_parse_database_url_rejects_bad_values(url):
    with pytest.raises(backup.BackupError):
        backup.parse_database_url(url)


def test_dump_filename_round_trip():
    moment = datetime(2026, 11, 5, 3, 0, 0)
    name = backup.dump_filename(moment)
    assert name == "wow-20261105-030000.dump"
    assert backup.parse_dump_time(Path(name)) == moment


def test_parse_dump_time_ignores_other_names():
    for name in ("wow-latest.dump", "other-20261105-030000.dump", "wow-壞掉.dump"):
        assert backup.parse_dump_time(Path(name)) is None


def test_expired_dumps_keeps_newest_even_when_old(tmp_path):
    now = datetime(2026, 11, 20, 12, 0, 0)
    old = tmp_path / backup.dump_filename(now - timedelta(days=40))
    middle = tmp_path / backup.dump_filename(now - timedelta(days=20))
    fresh = tmp_path / backup.dump_filename(now - timedelta(days=1))
    for path in (old, middle, fresh):
        path.write_bytes(b"x")

    first = backup.expired_dumps([old, middle, fresh], keep_days=14, now=now)
    assert first == [old, middle]

    # 只剩一份很舊的 dump 時不能刪到沒有備份。
    assert backup.expired_dumps([old], keep_days=14, now=now) == []


def test_expired_dumps_skips_unknown_names(tmp_path):
    now = datetime(2026, 11, 20)
    weird = tmp_path / "wow-manual.dump"
    weird.write_bytes(b"x")
    assert backup.expired_dumps([weird], keep_days=1, now=now) == []


def test_human_size():
    assert backup.human_size(512) == "512 B"
    assert backup.human_size(1536) == "1.5 KB"
    assert backup.human_size(5 * 1024 * 1024) == "5.0 MB"


def test_pg_dump_major():
    assert backup.pg_dump_major("pg_dump (PostgreSQL) 18.6 (Ubuntu 18.6-0)") == 18
    assert backup.pg_dump_major("pg_dump (PostgreSQL) 16.3") == 16
    assert backup.pg_dump_major("沒有版本資訊") is None


def test_build_dump_argv_never_contains_password():
    target = backup.DatabaseTarget(
        host="db", port=5432, user="student", password="P@ssw0rd", dbname="wow"
    )
    argv = backup.build_dump_argv(target, Path("/tmp/x.dump"))
    assert "P@ssw0rd" not in " ".join(argv)
    assert "--format=custom" in argv
    assert "--no-owner" in argv and "--no-privileges" in argv


def test_environment_puts_password_in_env_not_argv(monkeypatch):
    monkeypatch.setattr(
        backup,
        "settings",
        SimpleNamespace(
            database_url="postgresql+psycopg://student:P%40ssw0rd@db:5432/wow"
        ),
    )
    env = backup._environment()
    assert env["PGPASSWORD"] == "P@ssw0rd"
    assert env["PGCONNECT_TIMEOUT"] == "10"


def _patch_environment(monkeypatch, tmp_path, *, dump_body: bytes = b"PGDMP" + b"x" * 64):
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path)
    monkeypatch.setattr(
        backup,
        "settings",
        SimpleNamespace(database_url="postgresql://student:pw@db:5432/wow"),
    )
    monkeypatch.setattr(backup, "_tool_version", lambda tool: "pg_dump (PostgreSQL) 18.6")
    monkeypatch.setattr(backup, "_server_major", lambda target: 18)
    monkeypatch.setattr(backup, "_check_space", lambda directory: None)
    monkeypatch.setattr(backup, "sha256_of", lambda path: "deadbeef")

    def fake_run_tool(argv, *, env, echo=False):
        if argv[0] == "pg_dump":
            output = Path(argv[-1].split("=", 1)[1])
            output.write_bytes(dump_body)
            return 0, "pg_dump: 完成\n"
        if argv[0] == "pg_restore":
            return 0, "; TOC\n1; 0 0 TABLE wow house postgres\n2; 0 0 TABLE wow member postgres\n"
        return 0, ""

    monkeypatch.setattr(backup, "run_tool", fake_run_tool)


def test_main_writes_dump_with_restricted_mode(monkeypatch, tmp_path):
    _patch_environment(monkeypatch, tmp_path)

    assert backup.main(["--keep-days", "14"]) == 0

    dumps = list(tmp_path.glob("wow-*.dump"))
    assert len(dumps) == 1
    assert not list(tmp_path.glob("*.partial"))
    assert os.stat(dumps[0]).st_mode & 0o777 == 0o600


def test_main_removes_partial_file_when_dump_fails(monkeypatch, tmp_path):
    _patch_environment(monkeypatch, tmp_path)

    def failing_run_tool(argv, *, env, echo=False):
        if argv[0] == "pg_dump":
            Path(argv[-1].split("=", 1)[1]).write_bytes("半個檔案".encode())
            return 1, "pg_dump: error: 連線失敗\n"
        return 0, ""

    monkeypatch.setattr(backup, "run_tool", failing_run_tool)

    assert backup.main([]) == 1
    assert not list(tmp_path.glob("*.partial"))
    assert not list(tmp_path.glob("wow-*.dump"))


def test_main_rejects_empty_toc(monkeypatch, tmp_path):
    _patch_environment(monkeypatch, tmp_path)

    def fake_run_tool(argv, *, env, echo=False):
        if argv[0] == "pg_dump":
            Path(argv[-1].split("=", 1)[1]).write_bytes(b"PGDMP")
            return 0, ""
        if argv[0] == "pg_restore":
            return 0, "; 空檔案\n"
        return 0, ""

    monkeypatch.setattr(backup, "run_tool", fake_run_tool)

    assert backup.main([]) == 1
    assert not list(tmp_path.glob("wow-*.dump"))


def test_main_dry_run_writes_nothing(monkeypatch, tmp_path):
    _patch_environment(monkeypatch, tmp_path)
    old = tmp_path / backup.dump_filename(datetime.now() - timedelta(days=30))
    old.write_bytes(b"old")

    assert backup.main(["--keep-days", "14", "--dry-run"]) == 0

    assert old.exists()  # 試跑不刪檔
    assert not list(tmp_path.glob("*.partial"))
    assert list(tmp_path.glob("wow-*.dump")) == [old]


def test_main_dry_run_reports_expired_files(monkeypatch, tmp_path, capsys):
    _patch_environment(monkeypatch, tmp_path)
    old = tmp_path / backup.dump_filename(datetime.now() - timedelta(days=30))
    old.write_bytes(b"old")
    fresh = tmp_path / backup.dump_filename(datetime.now() - timedelta(days=1))
    fresh.write_bytes(b"fresh")

    assert backup.main(["--keep-days", "14", "--dry-run"]) == 0
    output = capsys.readouterr().out
    assert old.name in output
    assert fresh.name not in output


def test_main_prunes_expired_dumps(monkeypatch, tmp_path):
    _patch_environment(monkeypatch, tmp_path)
    old = tmp_path / backup.dump_filename(datetime.now() - timedelta(days=30))
    old.write_bytes(b"old")

    assert backup.main(["--keep-days", "14"]) == 0

    assert not old.exists()
    assert len(list(tmp_path.glob("wow-*.dump"))) == 1


def test_main_reports_client_version_too_old(monkeypatch, tmp_path):
    _patch_environment(monkeypatch, tmp_path)
    monkeypatch.setattr(backup, "_tool_version", lambda tool: "pg_dump (PostgreSQL) 15.4")
    monkeypatch.setattr(backup, "_server_major", lambda target: 18)

    assert backup.main([]) == 1
    assert not list(tmp_path.glob("wow-*.dump"))
