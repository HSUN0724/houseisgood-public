"""批次任務目錄：只認 `scripts/` 底下自帶表頭的 Python 檔。

**這裡是唯一能決定「後台可以跑什麼」的地方**，而且判斷依據是檔案內容：

* 只有 `wow_site/scripts/*.py` 會被掃描（不遞迴、跳過 `__init__.py` 與底線開頭）。
* 檔案 docstring 裡要有一段 `---` 包起來的 YAML 表頭；沒有表頭就當作一般工具腳本。
* 表頭宣告 `runner`、逾時上限、預設間隔與**參數**，後台只填參數值。

表頭只會被 `ast` 解析，**不會 import 或執行**檔案。要新增一個可跑的批次：
在腳本加上表頭 → PR → 部署，後台就會看到它。
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from backend.config.settings import PROJECT_ROOT

BATCH_DIR = PROJECT_ROOT / "scripts"
MODULE_PREFIX = "scripts"

PARAM_TYPES = ("str", "int", "float", "bool", "choice")
RUNNERS = ("server", "windows")

_NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_MODULE = re.compile(r"^scripts\.([A-Za-z_][A-Za-z0-9_]*)$")

#: 參數值的型別上限；避免有人把整個檔案塞進表單。
MAX_STRING_LENGTH = 2000
MAX_PARAMS = 20


class BatchHeaderError(ValueError):
    """表頭格式錯誤；該檔案不會出現在後台。"""


class BatchParamError(ValueError):
    """參數值不符合表頭宣告。"""


@dataclass(frozen=True)
class BatchParam:
    name: str
    label: str
    type: str
    default: object | None
    required: bool
    minimum: float | None
    maximum: float | None
    choices: tuple[str, ...]
    help: str

    @property
    def flag(self) -> str:
        """`skip_images` → `--skip-images`。"""

        return "--" + self.name.replace("_", "-")


@dataclass(frozen=True)
class BatchSpec:
    module: str
    path: Path
    label: str
    runner: str
    timeout_seconds: int
    estimated_seconds: int
    default_every_minutes: int
    danger: bool
    params: tuple[BatchParam, ...]
    summary: str
    header: dict = field(default_factory=dict, repr=False)


@dataclass(frozen=True)
class BatchProblem:
    path: Path
    message: str


def _text(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BatchHeaderError(f"表頭欄位 {name} 必須是非空字串")
    return value.strip()


def _integer(value, name: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise BatchHeaderError(f"表頭欄位 {name} 必須是整數")
    if not minimum <= value <= maximum:
        raise BatchHeaderError(f"表頭欄位 {name} 必須介於 {minimum} 與 {maximum}")
    return value


def _coerce_scalar(value, kind: str, name: str):
    """把表頭裡的預設值轉成型別；錯誤訊息要指出是哪個參數。"""

    if kind == "str":
        if not isinstance(value, str) or len(value) > MAX_STRING_LENGTH:
            raise BatchHeaderError(f"參數 {name} 的預設值必須是字串")
        return value
    if kind == "bool":
        if not isinstance(value, bool):
            raise BatchHeaderError(f"參數 {name} 的預設值必須是 true／false")
        return value
    if kind in ("int", "float"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise BatchHeaderError(f"參數 {name} 的預設值必須是數字")
        if kind == "int" and not isinstance(value, int):
            raise BatchHeaderError(f"參數 {name} 的預設值必須是整數")
        return value
    if kind == "choice":
        if not isinstance(value, str):
            raise BatchHeaderError(f"參數 {name} 的預設值必須是字串")
        return value
    raise BatchHeaderError(f"參數 {name} 的型別 {kind} 不支援預設值")


def _parse_param(raw, seen: set[str]) -> BatchParam:
    if not isinstance(raw, dict):
        raise BatchHeaderError("params 的每一項都必須是對照表")
    name = _text(raw.get("name"), "params.name")
    if not _NAME.match(name):
        raise BatchHeaderError(f"參數名稱 {name!r} 只能用小寫字母、數字與底線，且以字母開頭")
    if name in seen:
        raise BatchHeaderError(f"參數名稱 {name} 重複")
    seen.add(name)

    kind = raw.get("type", "str")
    if kind not in PARAM_TYPES:
        raise BatchHeaderError(f"參數 {name} 的 type 必須是 {'／'.join(PARAM_TYPES)}")

    label = raw.get("label") or name
    help_text = raw.get("help") or ""
    if not isinstance(label, str) or not isinstance(help_text, str):
        raise BatchHeaderError(f"參數 {name} 的 label／help 必須是字串")

    required = raw.get("required", False)
    if not isinstance(required, bool):
        raise BatchHeaderError(f"參數 {name} 的 required 必須是 true／false")

    choices: tuple[str, ...] = ()
    if kind == "choice":
        raw_choices = raw.get("choices")
        if (not isinstance(raw_choices, list) or not raw_choices
                or any(not isinstance(item, str) or not item for item in raw_choices)):
            raise BatchHeaderError(f"參數 {name} 是 choice，必須提供非空的 choices 清單")
        choices = tuple(raw_choices)

    default = raw.get("default")
    if default is not None:
        if required:
            raise BatchHeaderError(f"參數 {name} 是必填，不要再給 default")
        default = _coerce_scalar(default, kind, name)
        if kind == "choice" and default not in choices:
            raise BatchHeaderError(f"參數 {name} 的預設值不在 choices 內")

    minimum = raw.get("min")
    maximum = raw.get("max")
    if kind in ("int", "float"):
        for value, key in ((minimum, "min"), (maximum, "max")):
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                raise BatchHeaderError(f"參數 {name} 的 {key} 必須是數字")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise BatchHeaderError(f"參數 {name} 的 min 不可大於 max")
        if default is not None:
            if minimum is not None and default < minimum:
                raise BatchHeaderError(f"參數 {name} 的預設值小於 min")
            if maximum is not None and default > maximum:
                raise BatchHeaderError(f"參數 {name} 的預設值大於 max")
    elif minimum is not None or maximum is not None:
        raise BatchHeaderError(f"參數 {name} 只有數字型別能設定 min／max")

    return BatchParam(
        name=name,
        label=label,
        type=kind,
        default=default,
        required=required,
        minimum=float(minimum) if minimum is not None else None,
        maximum=float(maximum) if maximum is not None else None,
        choices=choices,
        help=help_text,
    )


def _header_block(docstring: str) -> str | None:
    """取出第一組 `---` 之間的 YAML；沒有就回 `None`。"""

    lines = docstring.splitlines()
    start = next((index for index, line in enumerate(lines) if line.strip() == "---"), None)
    if start is None:
        return None
    for index in range(start + 1, len(lines)):
        if lines[index].strip() == "---":
            return "\n".join(lines[start + 1:index])
    raise BatchHeaderError("表頭缺少結尾的 ---")


def parse_source(source: str, *, path: Path, module: str) -> BatchSpec | None:
    """解析一份原始碼；沒有表頭回 `None`，表頭錯誤丟 :class:`BatchHeaderError`。"""

    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        raise BatchHeaderError(f"檔案無法解析：{error.msg}") from error

    docstring = ast.get_docstring(tree, clean=False)
    if not docstring:
        return None
    block = _header_block(docstring)
    if block is None:
        return None

    try:
        raw = yaml.safe_load(block)
    except yaml.YAMLError as error:
        raise BatchHeaderError(f"表頭不是合法 YAML：{error}") from error
    if not isinstance(raw, dict):
        raise BatchHeaderError("表頭必須是 key: value 的對照表")

    label = _text(raw.get("label"), "label")
    runner = raw.get("runner", "server")
    if runner not in RUNNERS:
        raise BatchHeaderError(f"runner 必須是 {'／'.join(RUNNERS)}")
    danger = raw.get("danger", False)
    if not isinstance(danger, bool):
        raise BatchHeaderError("danger 必須是 true／false")

    raw_params = raw.get("params", [])
    if not isinstance(raw_params, list):
        raise BatchHeaderError("params 必須是清單")
    if len(raw_params) > MAX_PARAMS:
        raise BatchHeaderError(f"參數最多 {MAX_PARAMS} 個")
    seen: set[str] = set()
    params = tuple(_parse_param(item, seen) for item in raw_params)

    summary = docstring.strip().splitlines()[0].strip()
    return BatchSpec(
        module=module,
        path=path,
        label=label,
        runner=runner,
        timeout_seconds=_integer(raw.get("timeout_seconds", 600), "timeout_seconds", minimum=1, maximum=86400),
        estimated_seconds=_integer(raw.get("estimated_seconds", 60), "estimated_seconds", minimum=0, maximum=86400),
        default_every_minutes=_integer(raw.get("default_every_minutes", 60), "default_every_minutes", minimum=1, maximum=1440),
        danger=danger,
        params=params,
        summary=summary,
        header=raw,
    )


_cache: dict[Path, tuple[int, int, BatchSpec | None, str | None]] = {}


def load_spec(path: Path) -> BatchSpec | None:
    """讀檔並解析（依 mtime／大小快取）；錯誤以 :class:`BatchHeaderError` 拋出。"""

    resolved = path.resolve()
    stat = resolved.stat()
    cached = _cache.get(resolved)
    if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
        if cached[3] is not None:
            raise BatchHeaderError(cached[3])
        return cached[2]

    module = f"{MODULE_PREFIX}.{resolved.stem}"
    try:
        spec = parse_source(resolved.read_text(encoding="utf-8"), path=resolved, module=module)
    except BatchHeaderError as error:
        _cache[resolved] = (stat.st_mtime_ns, stat.st_size, None, str(error))
        raise
    _cache[resolved] = (stat.st_mtime_ns, stat.st_size, spec, None)
    return spec


def _iter_files():
    for path in sorted(BATCH_DIR.glob("*.py")):
        if path.name.startswith("_") or path.name == "__init__.py":
            continue
        yield path


def discover() -> tuple[list[BatchSpec], list[BatchProblem]]:
    """掃描目錄；回傳（可用批次, 表頭壞掉的檔案）。"""

    specs: list[BatchSpec] = []
    problems: list[BatchProblem] = []
    for path in _iter_files():
        try:
            spec = load_spec(path)
        except BatchHeaderError as error:
            problems.append(BatchProblem(path=path, message=str(error)))
            continue
        except OSError as error:
            problems.append(BatchProblem(path=path, message=f"讀取失敗：{error}"))
            continue
        if spec is not None:
            specs.append(spec)
    specs.sort(key=lambda item: item.label)
    return specs, problems


def resolve_spec(module: str) -> BatchSpec | None:
    """模組名 → 表頭；不認得或不在目錄裡就回 `None`。"""

    matched = _MODULE.match(module or "")
    if matched is None:
        return None
    candidate = (BATCH_DIR / f"{matched.group(1)}.py").resolve()
    try:
        candidate.relative_to(BATCH_DIR.resolve())
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    try:
        return load_spec(candidate)
    except BatchHeaderError:
        return None


def _describe(param: BatchParam) -> str:
    if param.type == "choice":
        return f"必須是 {'／'.join(param.choices)} 其中之一"
    if param.type == "int":
        return "必須是整數"
    if param.type == "float":
        return "必須是數字"
    if param.type == "bool":
        return "必須是 true／false"
    return "必須是字串"


def _coerce_value(param: BatchParam, value):
    if param.type == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in ("true", "false"):
            return value.lower() == "true"
        raise BatchParamError(f"參數 {param.label} {_describe(param)}")
    if param.type == "choice":
        if not isinstance(value, str) or value not in param.choices:
            raise BatchParamError(f"參數 {param.label} {_describe(param)}")
        return value
    if param.type == "int":
        if isinstance(value, bool):
            raise BatchParamError(f"參數 {param.label} {_describe(param)}")
        if isinstance(value, int):
            number = value
        elif isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
            number = int(value.strip())
        else:
            raise BatchParamError(f"參數 {param.label} {_describe(param)}")
        return number
    if param.type == "float":
        if isinstance(value, bool):
            raise BatchParamError(f"參數 {param.label} {_describe(param)}")
        try:
            return float(value)
        except (TypeError, ValueError) as error:
            raise BatchParamError(f"參數 {param.label} {_describe(param)}") from error
    if not isinstance(value, str):
        raise BatchParamError(f"參數 {param.label} {_describe(param)}")
    if len(value) > MAX_STRING_LENGTH:
        raise BatchParamError(f"參數 {param.label} 太長（上限 {MAX_STRING_LENGTH} 字）")
    return value


def validate_params(spec: BatchSpec, values) -> dict:
    """用表頭檢查一組參數值；回傳補好預設值的字典。"""

    if values is None:
        values = {}
    if not isinstance(values, dict):
        raise BatchParamError("參數必須是物件")

    known = {param.name for param in spec.params}
    unknown = sorted(set(values) - known)
    if unknown:
        raise BatchParamError(f"不認得的參數：{'、'.join(unknown)}")

    resolved: dict = {}
    for param in spec.params:
        if param.name in values:
            value = _coerce_value(param, values[param.name])
        elif param.default is not None:
            value = param.default
        elif param.required:
            raise BatchParamError(f"缺少必填參數：{param.label}")
        else:
            continue
        if param.minimum is not None and value < param.minimum:
            raise BatchParamError(f"參數 {param.label} 不可小於 {param.minimum:g}")
        if param.maximum is not None and value > param.maximum:
            raise BatchParamError(f"參數 {param.label} 不可大於 {param.maximum:g}")
        resolved[param.name] = value
    return resolved


def params_argv(spec: BatchSpec | None, values: dict) -> tuple[str, ...]:
    """把參數展開成命令列旗標；bool 用 `--flag`／`--no-flag`。"""

    if spec is None:
        return ()
    argv: list[str] = []
    for param in spec.params:
        if param.name not in values:
            continue
        value = values[param.name]
        if param.type == "bool":
            argv.append(param.flag if value else "--no-" + param.flag[2:])
            continue
        argv.extend((param.flag, str(value)))
    return tuple(argv)


def command_preview(spec: BatchSpec | None, values: dict) -> str:
    """給後台顯示的實際指令（不含直譯器路徑）。"""

    if spec is None:
        return ""
    parts = ["python", "-m", spec.module, *params_argv(spec, values)]
    return " ".join(parts)
