"""圖片解碼：位元組或物件儲存 → EXIF 轉正後的 BGR ndarray。

批次偵測（`scripts/detect_house_images.py`）與房東背景辨識共用同一份
解碼規則，避免兩邊對「手機直拍照片」的處理不一致而讓框畫錯位置。

`numpy` / `Pillow` 延遲到函式內 import，讓未安裝 detection extra 的環境
仍可 import 本模組並啟動網站。
"""

from __future__ import annotations

import io
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Row:
    """一張待處理照片的識別資訊。"""

    house_id: int
    sort_order: int
    storage_key: str


@dataclass(slots=True)
class Decoded:
    row: Row
    image: object | None = None
    width: int | None = None
    height: int | None = None
    error: str | None = None


def decode_bgr(raw: bytes):
    """把圖片位元組解成 BGR ndarray。

    ``ImageOps.exif_transpose`` 讓手機直拍的旋轉照片轉正，否則框會落在
    錯誤的位置。失敗時直接拋出，由呼叫端決定如何記錄。
    """
    import numpy as np
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(raw)) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        # RGB(A) -> BGR，符合 ultralytics 對 ndarray 的慣例。
        return np.asarray(img)[:, :, ::-1].copy()


def decode_one(storage, row: Row) -> Decoded:
    """從物件儲存讀一張圖並解碼；單張壞檔不應中斷整批。"""
    try:
        arr = decode_bgr(storage.get(row.storage_key))
        return Decoded(
            row=row,
            image=arr,
            width=int(arr.shape[1]),
            height=int(arr.shape[0]),
        )
    except Exception as exc:
        return Decoded(row=row, error=f"讀取或解碼失敗：{exc}")
