"""SeaweedFS 的 S3 相容存取實作（boto3）。

SeaweedFS 提供 S3 gateway（見 repo 根目錄 `docker-compose.yml` 的 `seaweedfs`
服務，預設埠 8333），因此以 boto3 存取。刻意不在此建立全域 client、也不呼叫
``load_dotenv()``：client 由 ``create_seaweedfs_storage()`` 依 settings 建立，
再經 `deps.get_object_storage()` 注入，與 Session 同一原則。
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import boto3
from botocore import UNSIGNED
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from backend.config.settings import Settings
from backend.persistence.storage.base import ObjectStorageError

# SeaweedFS 不驗證 region，但 boto3 需要一個值才會簽章。
_REGION = "us-east-1"

# SeaweedFS 位於本機／內網，不需像雲端 S3 那樣寬鬆的重試與逾時——boto3 的預設值
# 會讓一次失敗的請求卡上數十秒。
_BOTO_CONFIG: dict[str, Any] = {
    "connect_timeout": 5.0,
    "read_timeout": 20.0,
    "retries": {"max_attempts": 2, "mode": "standard"},
    # SeaweedFS 的 bucket 位於路徑而非子網域；固定 path-style，避免 boto3 依主機
    # 名稱自動判斷而選錯。
    "s3": {"addressing_style": "path"},
}


class SeaweedFSStorage:
    """以 boto3 存取 SeaweedFS S3 gateway 的 ``ObjectStorage`` 實作。"""

    def __init__(self, client: Any, bucket: str, public_url: str) -> None:
        self._client = client
        self._bucket = bucket
        self._public_url = public_url.rstrip("/")

    def put(self, key: str, data: bytes, content_type: str) -> None:
        try:
            self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
        except (BotoCoreError, ClientError) as exc:
            raise ObjectStorageError(f"寫入物件失敗：{key}（{exc}）") from exc

    def get(self, key: str) -> bytes:
        try:
            resp = self._client.get_object(Bucket=self._bucket, Key=key)
            # 內容要到 read() 才真正下載；串流中斷也在這裡發生，故須留在 try 內。
            return resp["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise ObjectStorageError(f"讀取物件失敗：{key}（{exc}）") from exc

    def delete(self, key: str) -> None:
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            raise ObjectStorageError(f"刪除物件失敗：{key}（{exc}）") from exc

    def url(self, key: str) -> str:
        """純組裝：``<public_url>/<bucket>/<key>``（key 逐段編碼）。"""
        return f"{self._public_url}/{self._bucket}/{quote(key, safe='/')}"


def create_s3_client(settings: Settings) -> Any:
    """依 settings 建立 boto3 的 S3 client（建立時不連線）。

    物件儲存與維運腳本（如 `scripts/backfill_storage_key.py`）共用同一組連線
    參數，避免兩邊各寫一份而走鐘。未提供帳密時改用匿名（unsigned）請求，
    對應 docker-compose 的預設設定。
    """
    kwargs: dict[str, Any] = {
        "endpoint_url": settings.s3_endpoint,
        "region_name": _REGION,
    }
    config_kwargs: dict[str, Any] = dict(_BOTO_CONFIG)
    secret = settings.s3_secret_access_key.get_secret_value()
    if settings.s3_access_key_id and secret:
        kwargs["aws_access_key_id"] = settings.s3_access_key_id
        kwargs["aws_secret_access_key"] = secret
    else:
        config_kwargs["signature_version"] = UNSIGNED
    kwargs["config"] = BotoConfig(**config_kwargs)

    return boto3.client("s3", **kwargs)


def create_seaweedfs_storage(settings: Settings) -> SeaweedFSStorage:
    """依 settings 建立 boto3 client 與 ``SeaweedFSStorage``。

    client 建立時不會連線，因此未設定或連不到 SeaweedFS 時服務仍可啟動，
    真正存取圖片時才失敗。
    """
    client = create_s3_client(settings)
    # 對外網址未設定時沿用連線端點。
    public_url = settings.s3_public_url or settings.s3_endpoint
    return SeaweedFSStorage(client, settings.s3_bucket, public_url)
