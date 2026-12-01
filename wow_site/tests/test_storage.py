"""物件儲存（`persistence/storage`）的單元測試。

以假的 S3 client 驗證 put / get / delete / url 與 client 的建立參數，
不需要連線 SeaweedFS。
"""

import pytest
from botocore import UNSIGNED
from botocore.exceptions import ClientError, ResponseStreamingError

from backend.config.settings import Settings
from backend.persistence.storage import seaweedfs
from backend.persistence.storage.base import ObjectStorage, ObjectStorageError
from backend.persistence.storage.seaweedfs import (
    SeaweedFSStorage,
    create_seaweedfs_storage,
)


class _Body:
    """回應主體；可設定 ``read()`` 時要拋出的例外，模擬下載中斷。"""

    def __init__(self, data: bytes, read_error: Exception | None = None) -> None:
        self._data = data
        self._read_error = read_error

    def read(self) -> bytes:
        if self._read_error is not None:
            raise self._read_error
        return self._data


class FakeS3:
    """只實作 ``SeaweedFSStorage`` 會用到的三個方法。"""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.deleted: list[tuple[str, str]] = []
        self.read_error: Exception | None = None

    def put_object(self, Bucket, Key, Body, ContentType):  # noqa: N803 - boto3 參數名
        self.objects[(Bucket, Key)] = (Body, ContentType)

    def get_object(self, Bucket, Key):  # noqa: N803
        if (Bucket, Key) not in self.objects:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "Not Found"}},
                "GetObject",
            )
        body, _ = self.objects[(Bucket, Key)]
        return {"Body": _Body(body, self.read_error)}

    def delete_object(self, Bucket, Key):  # noqa: N803
        self.objects.pop((Bucket, Key), None)
        self.deleted.append((Bucket, Key))


@pytest.fixture
def fake_s3() -> FakeS3:
    return FakeS3()


@pytest.fixture
def storage(fake_s3: FakeS3) -> SeaweedFSStorage:
    return SeaweedFSStorage(fake_s3, "rental-images", "http://localhost:8333")


# --- ObjectStorage 介面 ---


def test_satisfies_object_storage_protocol(storage: SeaweedFSStorage) -> None:
    assert isinstance(storage, ObjectStorage)


def test_put_stores_body_and_content_type(
    storage: SeaweedFSStorage, fake_s3: FakeS3
) -> None:
    storage.put("591/12345/0.jpg", b"\xff\xd8data", "image/jpeg")
    assert fake_s3.objects[("rental-images", "591/12345/0.jpg")] == (
        b"\xff\xd8data",
        "image/jpeg",
    )


def test_get_roundtrip(storage: SeaweedFSStorage) -> None:
    storage.put("k.jpg", b"\xff\xd8data", "image/jpeg")
    assert storage.get("k.jpg") == b"\xff\xd8data"


def test_get_missing_raises(storage: SeaweedFSStorage) -> None:
    with pytest.raises(ObjectStorageError):
        storage.get("nope.jpg")


def test_get_wraps_streaming_error(storage: SeaweedFSStorage, fake_s3: FakeS3) -> None:
    storage.put("k.jpg", b"\xff\xd8data", "image/jpeg")
    fake_s3.read_error = ResponseStreamingError(error=RuntimeError("connection lost"))
    with pytest.raises(ObjectStorageError):
        storage.get("k.jpg")


def test_delete_removes_object(storage: SeaweedFSStorage, fake_s3: FakeS3) -> None:
    storage.put("k.jpg", b"\xff\xd8data", "image/jpeg")
    storage.delete("k.jpg")
    assert fake_s3.deleted == [("rental-images", "k.jpg")]
    with pytest.raises(ObjectStorageError):
        storage.get("k.jpg")


def test_delete_missing_is_not_an_error(storage: SeaweedFSStorage) -> None:
    storage.delete("nope.jpg")


# --- url() ---


def test_url_is_pure_assembly(storage: SeaweedFSStorage) -> None:
    assert storage.url("591/12345/0.jpg") == (
        "http://localhost:8333/rental-images/591/12345/0.jpg"
    )


def test_url_encodes_key_segments(storage: SeaweedFSStorage) -> None:
    assert storage.url("591/1/我的 圖.jpg") == (
        "http://localhost:8333/rental-images/591/1/%E6%88%91%E7%9A%84%20%E5%9C%96.jpg"
    )


def test_url_strips_trailing_slash_on_public_url() -> None:
    s = SeaweedFSStorage(FakeS3(), "b", "http://host:8333/")
    assert s.url("k") == "http://host:8333/b/k"


# --- create_seaweedfs_storage() ---


@pytest.fixture
def captured_client(monkeypatch: pytest.MonkeyPatch) -> dict:
    """攔截 ``boto3.client``，回傳它收到的參數。"""
    captured: dict = {}

    def fake_client(service_name: str, **kwargs):
        captured["service_name"] = service_name
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(seaweedfs.boto3, "client", fake_client)
    return captured


def test_client_is_path_style(captured_client: dict) -> None:
    create_seaweedfs_storage(Settings())
    assert captured_client["service_name"] == "s3"
    assert captured_client["config"].s3["addressing_style"] == "path"


def test_client_uses_credentials_when_provided(captured_client: dict) -> None:
    create_seaweedfs_storage(
        Settings(s3_access_key_id="key-id", s3_secret_access_key="secret")
    )
    assert captured_client["aws_access_key_id"] == "key-id"
    assert captured_client["aws_secret_access_key"] == "secret"
    assert captured_client["config"].signature_version != UNSIGNED


def test_client_is_unsigned_without_credentials(captured_client: dict) -> None:
    create_seaweedfs_storage(Settings(s3_access_key_id="", s3_secret_access_key=""))
    assert "aws_access_key_id" not in captured_client
    assert captured_client["config"].signature_version == UNSIGNED


def test_public_url_falls_back_to_endpoint(captured_client: dict) -> None:
    storage = create_seaweedfs_storage(
        Settings(s3_endpoint="http://seaweed:8333", s3_public_url=None)
    )
    assert storage.url("k.jpg") == "http://seaweed:8333/rental-images/k.jpg"


def test_public_url_overrides_endpoint(captured_client: dict) -> None:
    storage = create_seaweedfs_storage(
        Settings(
            s3_endpoint="http://internal:8333",
            s3_public_url="https://cdn.example.com",
        )
    )
    assert storage.url("k.jpg") == "https://cdn.example.com/rental-images/k.jpg"
