"""偵測後端共用工具。

此模組刻意不在頂層 import torch，維持輕量：即使未安裝偵測依賴，
registry 仍可安全 import 這裡。
"""

from __future__ import annotations

import structlog

logger = structlog.get_logger("detection.device")


def resolve_device(preferred: str | None = None) -> str:
    """解析實際推論裝置：cuda → mps → cpu（'auto' 或 None 時自動偵測）。"""
    if preferred and preferred != "auto":
        return preferred
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if torch.backends.mps.is_available():
            return "mps"
    except Exception as exc:  # pragma: no cover - torch 不存在等
        logger.warning("detection.device.fallback_cpu", exc_info=True, detail=str(exc))
    return "cpu"
