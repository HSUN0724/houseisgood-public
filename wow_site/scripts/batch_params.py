"""批次程式的參數入口：從自己的表頭產生 argparse。

表頭是唯一來源——後台表單的欄位、實際送出的命令列、`--help` 的說明，
全部都由同一段 YAML 產生，不會出現「畫面有欄位、程式不認得」的情況。

用法：

    from scripts.batch_params import load_params

    config = load_params()          # {"mode": "scan", "limit": 20}
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


def load_params(*, path: str | Path | None = None, argv: list[str] | None = None) -> dict:
    """解析命令列參數並回傳字典。

    `path` 預設是呼叫端自己的檔案；測試或工具可以明給。
    """

    from backend.jobs.batches import load_spec

    target = Path(path) if path is not None else Path(sys.modules["__main__"].__file__)
    spec = load_spec(target)
    if spec is None:
        raise RuntimeError(f"{target.name} 沒有批次表頭，無法解析參數")

    parser = argparse.ArgumentParser(description=spec.summary or spec.label)
    for param in spec.params:
        options: dict = {
            "dest": param.name,
            "default": param.default,
            "help": param.help or param.label,
            "required": param.required,
        }
        if param.type == "bool":
            parser.add_argument(param.flag, action=argparse.BooleanOptionalAction, **options)
        elif param.type == "choice":
            parser.add_argument(param.flag, choices=param.choices, **options)
        elif param.type == "int":
            parser.add_argument(param.flag, type=int, **options)
        elif param.type == "float":
            parser.add_argument(param.flag, type=float, **options)
        else:
            parser.add_argument(param.flag, type=str, **options)

    return vars(parser.parse_args(argv))
