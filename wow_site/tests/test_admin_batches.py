"""批次目錄的表頭解析與參數驗證；不執行任何批次程式。"""
from pathlib import Path

import pytest

from backend.jobs import batches


HEADER = '''"""同步 591 房源。

---
label: 591 同步
runner: windows
timeout_seconds: 3600
estimated_seconds: 900
default_every_minutes: 30
danger: true
params:
  - name: mode
    label: 執行模式
    type: choice
    choices: [scan, import-new]
    default: scan
  - name: limit
    label: 筆數上限
    type: int
    default: 20
    min: 1
    max: 500
  - name: tag
    label: 標籤
    type: str
    help: 空白代表不篩選
  - name: skip_images
    label: 略過圖片
    type: bool
    default: false
---
"""
'''


def write(tmp_path: Path, name: str, source: str) -> Path:
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    return path


def spec_from(tmp_path, source=HEADER, name="demo.py"):
    monkeypatch_dir = tmp_path
    path = write(monkeypatch_dir, name, source)
    return batches.parse_source(source, path=path, module="scripts.demo")


def test_header_is_parsed_without_executing_the_file(tmp_path):
    marker = tmp_path / "executed"
    source = HEADER + f"\nPath({str(marker)!r}).write_text('ran')\n"
    spec = spec_from(tmp_path, source)
    assert not marker.exists()
    assert spec.label == "591 同步"
    assert spec.runner == "windows"
    assert spec.timeout_seconds == 3600
    assert spec.estimated_seconds == 900
    assert spec.default_every_minutes == 30
    assert spec.danger is True
    assert spec.summary == "同步 591 房源。"
    assert [param.name for param in spec.params] == ["mode", "limit", "tag", "skip_images"]
    assert spec.params[0].choices == ("scan", "import-new")
    assert spec.params[1].minimum == 1 and spec.params[1].maximum == 500


def test_file_without_a_header_is_not_a_batch(tmp_path):
    source = '"""一般的工具腳本。"""\n\nprint("hi")\n'
    assert spec_from(tmp_path, source) is None


def test_missing_closing_marker_is_rejected(tmp_path):
    source = '"""說明。\n\n---\nlabel: 半個表頭\n"""\n'
    with pytest.raises(batches.BatchHeaderError):
        spec_from(tmp_path, source)


@pytest.mark.parametrize(
    "header",
    [
        "label: 沒問題\nrunner: mainframe\n",          # runner 不在清單
        "runner: server\n",                              # 缺 label
        "label: x\ntimeout_seconds: 0\n",                # 逾時下限
        "label: x\ndanger: yes-please\n",                # danger 不是 bool
        "label: x\nparams:\n  - name: Bad-Name\n",       # 參數名稱格式
        "label: x\nparams:\n  - name: a\n  - name: a\n", # 重複名稱
        "label: x\nparams:\n  - name: a\n    type: choice\n",          # choice 沒 choices
        "label: x\nparams:\n  - name: a\n    type: int\n    min: 5\n    max: 1\n",  # min > max
        "label: x\nparams:\n  - name: a\n    type: int\n    default: 9\n    max: 5\n",  # 預設超出範圍
        "label: x\nparams:\n  - name: a\n    type: str\n    min: 1\n",  # 非數字卻有 min
        "label: x\nparams:\n  - name: a\n    required: true\n    default: 1\n",  # 必填又給預設
    ],
)
def test_invalid_headers_are_rejected(tmp_path, header):
    source = f'"""說明。\n\n---\n{header}---\n"""\n'
    with pytest.raises(batches.BatchHeaderError):
        spec_from(tmp_path, source)


def test_broken_yaml_is_rejected(tmp_path):
    source = '"""說明。\n\n---\nlabel: [unclosed\n---\n"""\n'
    with pytest.raises(batches.BatchHeaderError):
        spec_from(tmp_path, source)


def test_validate_params_fills_defaults_and_coerces(tmp_path):
    spec = spec_from(tmp_path)
    values = batches.validate_params(spec, {"limit": "100"})
    assert values == {"mode": "scan", "limit": 100, "skip_images": False}
    assert batches.validate_params(spec, {"tag": "  台北  "})["tag"] == "  台北  "


@pytest.mark.parametrize(
    "values",
    [
        {"nope": 1},                  # 未知參數
        {"limit": 0},                 # 小於 min
        {"limit": 501},               # 大於 max
        {"limit": "many"},            # 型別錯
        {"limit": True},              # bool 不是 int
        {"mode": "delete-all"},       # 不在 choices
        {"skip_images": "maybe"},     # 不是 bool
        {"tag": 5},                   # 不是字串
    ],
)
def test_validate_params_rejects_bad_values(tmp_path, values):
    spec = spec_from(tmp_path)
    with pytest.raises(batches.BatchParamError):
        batches.validate_params(spec, values)


def test_required_param_must_be_supplied(tmp_path):
    source = (
        '"""說明。\n\n---\nlabel: x\nparams:\n'
        "  - name: target\n    type: str\n    required: true\n---\n\"\"\"\n"
    )
    spec = spec_from(tmp_path, source)
    with pytest.raises(batches.BatchParamError):
        batches.validate_params(spec, {})
    assert batches.validate_params(spec, {"target": "台北"})["target"] == "台北"


def test_params_argv_matches_the_documented_flags(tmp_path):
    spec = spec_from(tmp_path)
    values = {"mode": "import-new", "limit": 20, "tag": "台北 大安", "skip_images": True}
    assert batches.params_argv(spec, values) == (
        "--mode", "import-new", "--limit", "20", "--tag", "台北 大安", "--skip-images",
    )
    assert batches.params_argv(spec, {"skip_images": False}) == ("--no-skip-images",)
    assert batches.params_argv(None, {"x": 1}) == ()


def test_command_preview_shows_the_real_invocation(tmp_path):
    spec = spec_from(tmp_path)
    values = batches.validate_params(spec, {"limit": 5})
    assert batches.command_preview(spec, values) == (
        "python -m scripts.demo --mode scan --limit 5 --no-skip-images"
    )


def test_discover_skips_plain_scripts_and_reports_broken_headers(tmp_path, monkeypatch):
    monkeypatch.setattr(batches, "BATCH_DIR", tmp_path)
    write(tmp_path, "__init__.py", "")
    write(tmp_path, "_private.py", '"""私有。"""\n')
    write(tmp_path, "plain.py", '"""一般工具。"""\n')
    write(tmp_path, "good.py", HEADER)
    write(tmp_path, "broken.py", '"""說明。\n\n---\nlabel: x\nrunner: nope\n---\n"""\n')
    specs, problems = batches.discover()
    assert [spec.module for spec in specs] == ["scripts.good"]
    assert [problem.path.name for problem in problems] == ["broken.py"]


def test_resolve_spec_only_accepts_files_inside_the_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(batches, "BATCH_DIR", tmp_path)
    write(tmp_path, "good.py", HEADER)
    assert batches.resolve_spec("scripts.good").label == "591 同步"
    assert batches.resolve_spec("scripts.__init__") is None
    assert batches.resolve_spec("scripts.missing") is None
    assert batches.resolve_spec("../../etc/passwd") is None
    assert batches.resolve_spec("scripts.good; rm -rf /") is None
    assert batches.resolve_spec("other.good") is None


def test_header_changes_are_picked_up_by_mtime(tmp_path, monkeypatch):
    monkeypatch.setattr(batches, "BATCH_DIR", tmp_path)
    path = write(tmp_path, "good.py", HEADER)
    assert batches.resolve_spec("scripts.good").label == "591 同步"
    path.write_text(HEADER.replace("591 同步", "改過名稱"), encoding="utf-8")
    assert batches.resolve_spec("scripts.good").label == "改過名稱"


def test_real_scripts_directory_has_no_broken_headers():
    """真實目錄裡不能有壞掉的新表頭；壞掉只會在後台顯示成一筆 problem。"""

    specs, problems = batches.discover()
    assert problems == [], [f"{item.path.name}: {item.message}" for item in problems]
    assert "scripts.backup_database" in [spec.module for spec in specs]

