"""簡單的行程內頻率限制。

只在單一 process 內計數；多 worker／多實例要改用 Redis 或反向代理。
"""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import HTTPException

_LOCK = threading.Lock()
_HITS: dict[tuple[str, str], deque[float]] = {}


def check(bucket: str, key: str, limit: int, window_seconds: int) -> None:
    """超過限制時丟 429，並帶上 Retry-After。"""
    now = time.monotonic()
    with _LOCK:
        hits = _HITS.setdefault((bucket, key), deque())
        while hits and now - hits[0] >= window_seconds:
            hits.popleft()
        if len(hits) >= limit:
            retry_after = max(1, int(window_seconds - (now - hits[0])))
            raise HTTPException(
                status_code=429,
                detail="請求太頻繁，請稍後再試",
                headers={"Retry-After": str(retry_after)},
            )
        hits.append(now)
