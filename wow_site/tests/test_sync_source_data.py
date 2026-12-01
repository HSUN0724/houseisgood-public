"""`sync_source_data.py` 的純函式測試；真正的 dump／COPY 由 ops 流程驗證。"""

from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from scripts.sync_source_data import (
    SYNC_TABLES,
    analyze_statement,
    content_type_for,
    copy_objects,
    dumped_tables,
    object_index,
    pending_objects,
    post_script,
    source_s3_config,
    target_s3_config,
    truncate_statement,
)

BASELINE_DIR = Path(__file__).resolve().parents[1] / "alembic" / "baseline"


def test_sync_tables_cover_every_baseline_table() -> None:
    """來源表清單要和 alembic baseline 一致，避免漏同步或同步到不存在的表。"""
    baseline: set[str] = set()
    for name in ("lateterm.sql", "app.sql", "rentdezhun.sql"):
        for line in (BASELINE_DIR / name).read_text(encoding="utf-8").splitlines():
            if line.startswith("CREATE TABLE "):
                baseline.add(line.split(" ", 2)[2].split(" (", 1)[0])
    synced = {name for name in SYNC_TABLES if not name.startswith("wow.")}
    assert synced == baseline


def test_sync_tables_have_no_duplicates() -> None:
    assert len(SYNC_TABLES) == len(set(SYNC_TABLES))


def test_truncate_statement_lists_every_table_without_cascade() -> None:
    sql = truncate_statement(SYNC_TABLES)

    assert sql.startswith("TRUNCATE TABLE ")
    assert "CASCADE" not in sql.upper()
    for name in SYNC_TABLES:
        assert name in sql


def test_analyze_statement_lists_every_table() -> None:
    sql = analyze_statement(SYNC_TABLES)

    assert sql.startswith("ANALYZE ")
    for name in SYNC_TABLES:
        assert name in sql


def test_post_script_cleans_gin_before_analyze() -> None:
    sql = post_script(SYNC_TABLES, ["wow.ix_place_search_text_trgm"])

    assert sql.index("gin_clean_pending_list('wow.ix_place_search_text_trgm')") < sql.index("ANALYZE ")
    assert sql.rstrip().endswith(";")


def test_post_script_without_gin_still_rebuilds_and_analyzes() -> None:
    sql = post_script(SYNC_TABLES, [])

    # `wow.place` 的 trigram 不在 SYNC_TABLES 內就沒有這段；但 bigram 的
    # GIN 一定會清 pending list（它是同步時重建的）。
    assert "ix_place_search_text_trgm" not in sql
    assert "gin_clean_pending_list('wow.ix_listing_bigram_gin')" in sql
    # 載入後一定要重建去重標籤表與 bigram，再更新統計。
    assert "TRUNCATE wow.listing_detection;" in sql
    assert "INSERT INTO wow.listing_detection" in sql
    assert "TRUNCATE wow.listing_bigram;" in sql
    assert "INSERT INTO wow.listing_bigram" in sql
    assert "ANALYZE lateterm.listing" in sql
    assert sql.rstrip().endswith("ANALYZE wow.listing_bigram;")


def test_batch_header_is_discoverable() -> None:
    """後台批次目錄要看得到這支腳本，且參數與 argparse 一致。"""
    from backend.jobs.batches import resolve_spec

    spec = resolve_spec("scripts.sync_source_data")

    assert spec is not None
    assert spec.runner == "server"
    assert spec.danger is True
    assert [param.name for param in spec.params] == [
        "source_env",
        "target_env",
        "backup",
        "backup_dir",
        "workdir",
        "dump_only",
        "sync_images",
        "image_transfers",
        "dry_run",
    ]


def test_dumped_tables_reads_copy_headers_and_ignores_data(tmp_path: Path) -> None:
    dump = tmp_path / "source.sql"
    dump.write_text(
        "-- PostgreSQL database dump\n"
        "COPY lateterm.listing (id) FROM stdin;\n"
        "COPY this_looks_like_a_header (\n"
        "1\n"
        "\\.\n"
        "COPY lateterm.processed_data (id) FROM stdin;\n"
        "\\.\n"
        "COPY app.bus_stops (id) FROM stdin;\n"
        "1\n"
        "\\.\n",
        encoding="utf-8",
    )

    assert dumped_tables(dump) == {
        "lateterm.listing",
        "lateterm.processed_data",
        "app.bus_stops",
    }


class _FakePaginator:
    def __init__(self, pages: list[dict]) -> None:
        self._pages = pages

    def paginate(self, Bucket: str):  # noqa: N803 - boto3 的參數名
        assert Bucket
        yield from self._pages


class _FakeIndexClient:
    """只支援 `get_paginator("list_objects_v2")` 的假 client。"""

    def __init__(self, pages: list[dict]) -> None:
        self._pages = pages

    def get_paginator(self, name: str) -> _FakePaginator:
        assert name == "list_objects_v2"
        return _FakePaginator(self._pages)


class _FakeBody:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data


class _FakeSource:
    def __init__(self, objects: dict[str, bytes], failing: set[str] | None = None) -> None:
        self.objects = objects
        self.failing = failing or set()
        self.reads: list[str] = []

    def get_object(self, Bucket: str, Key: str) -> dict:  # noqa: N803 - boto3 的參數名
        assert Bucket
        self.reads.append(Key)
        if Key in self.failing:
            raise ClientError({"Error": {"Code": "InternalError", "Message": "boom"}}, "GetObject")
        return {
            "Body": _FakeBody(self.objects[Key]),
            "ContentType": "image/jpeg",
            "Metadata": {"mtime": "1793679607"},
        }


class _FakeTarget:
    def __init__(self) -> None:
        self.puts: list[dict] = []

    def put_object(self, **kwargs) -> None:  # noqa: ANN003 - boto3 用關鍵字參數
        self.puts.append(kwargs)


def test_source_s3_config_reads_source_env_values() -> None:
    config = source_s3_config(
        {
            "POSTGRES_IP": "100.64.0.10",
            "S3_ENDPOINT": "http://localhost:8333/",
            "S3_BUCKET": "/rental-images/",
            "S3_ACCESS_KEY_ID": "id",
            "S3_SECRET_ACCESS_KEY": "secret",
        }
    )

    assert config.endpoint == "http://localhost:8333"
    assert config.bucket == "rental-images"
    assert config.access_key == "id"
    assert config.secret_key == "secret"
    # 帳密不可以出現在 repr／log 裡。
    assert "secret" not in repr(config)


def test_s3_config_defaults_bucket_and_allows_anonymous() -> None:
    config = target_s3_config({"S3_ENDPOINT": "http://127.0.0.1:8333"})

    assert config.bucket == "rental-images"
    assert (config.access_key, config.secret_key) == ("", "")


def test_s3_config_requires_endpoint_with_hint() -> None:
    with pytest.raises(SystemExit) as source_error:
        source_s3_config({"POSTGRES_IP": "100.64.0.10"})
    assert "S3_ENDPOINT" in str(source_error.value)

    with pytest.raises(SystemExit) as target_error:
        target_s3_config({})
    assert "S3_ENDPOINT" in str(target_error.value)


def test_object_index_walks_every_page() -> None:
    client = _FakeIndexClient(
        [
            {"Contents": [{"Key": "591/1/1_001.jpg", "Size": 10}, {"Key": "promo/a.webp", "Size": 20}]},
            {"Contents": [{"Key": "591/2/2_001.jpg", "Size": 30}]},
            {},  # 空頁也要能處理
        ]
    )

    assert object_index(client, "rental-images") == {
        "591/1/1_001.jpg": 10,
        "promo/a.webp": 20,
        "591/2/2_001.jpg": 30,
    }


def test_pending_objects_flags_missing_and_resized() -> None:
    source = {"a.jpg": 10, "b.jpg": 20, "c.jpg": 30}
    target = {"a.jpg": 10, "b.jpg": 99, "extra.jpg": 5}

    # 大小不同（b）視為要覆蓋；目標多出來的 extra 不影響。
    assert pending_objects(source, target) == ["b.jpg", "c.jpg"]


def test_pending_objects_is_empty_when_identical() -> None:
    source = {"a.jpg": 10, "b.jpg": 20}

    assert pending_objects(source, dict(source)) == []


def test_content_type_for_prefers_reported_value() -> None:
    assert content_type_for("a.jpg", "image/jpeg") == "image/jpeg"
    assert content_type_for("a.webp", "binary/octet-stream") == "image/webp"
    assert content_type_for("noext", None) == "application/octet-stream"


def test_copy_objects_reports_success_and_failures() -> None:
    source = _FakeSource({"a.jpg": b"aaa", "b.jpg": b"bbb", "c.jpg": b"ccc"}, failing={"b.jpg"})
    target = _FakeTarget()

    copied, failed = copy_objects(
        source, target, "rental-images", "rental-images", ["a.jpg", "b.jpg", "c.jpg"], workers=2
    )

    assert copied == 2
    assert {key for key, _ in failed} == {"b.jpg"}
    assert {put["Key"] for put in target.puts} == {"a.jpg", "c.jpg"}
    # 內容與 metadata 要原樣帶過去，否則 mtime 之類的資訊會掉。
    assert all(put["ContentType"] == "image/jpeg" for put in target.puts)
    assert all(put["Metadata"] == {"mtime": "1793679607"} for put in target.puts)
