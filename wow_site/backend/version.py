"""應用程式版本，單一來源為 ``pyproject.toml``。

`pyproject.toml` 設了 ``[tool.uv] package = false``，專案不會被安裝成
distribution，因此無法用 ``importlib.metadata.version("house-web")`` 取得版本，
改為執行期讀取 ``pyproject.toml``；讀不到時退回 ``_FALLBACK``。
"""

from __future__ import annotations

import tomllib
from pathlib import Path

_PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
_FALLBACK = "1.0.0"


def _read_version() -> str:
    try:
        data = tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))
        return str(data["project"]["version"])
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return _FALLBACK


__version__ = _read_version()
