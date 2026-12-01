# YOLO 推論測試工具 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or the Execute Plan phase of superpowers:sunnydata-design to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 建立一支能載入 `runs/detect/house_v1/weights/best.pt`，對圖片、圖片資料夾或影片執行偵測並儲存標註結果的 Python CLI 工具。

**Architecture:** `scripts/test_yolo.py` 負責專案根目錄路徑解析、CLI 驗證、延遲載入 Ultralytics、執行推論與輸出文字摘要。單元測試以注入假的 YOLO factory 驗證呼叫及摘要，不載入真實模型；最後再以 `.venv-yolo`、現有 `best.pt` 和一張 test 圖片完成整合驗證。

**Tech Stack:** Python 3.12、標準函式庫 `argparse`/`pathlib`/`unittest`、Ultralytics YOLO26

---

## File Structure Mapping

- Create `scripts/test_yolo.py`: CLI 入口、路徑與參數驗證、YOLO 推論及終端摘要。
- Create `tests/test_yolo_inference.py`: 不依賴 Ultralytics 或 GPU 的 CLI 單元測試。
- Modify `ml/yolo/README.md`: 提供單張圖片、資料夾、影片及可選參數的實際執行範例。

## Vertical Slice

1. **YOLO 本機推論工具**：從 CLI 輸入來源，經過路徑驗證與 `best.pt` 推論，輸出標註檔和可讀摘要；單元測試、文件及真實推論證據都包含在同一切片。Blocking edges: none。

### Task 1: Test-drive the inference CLI

**Files:**
- Create: `tests/test_yolo_inference.py`
- Create: `scripts/test_yolo.py`

- [x] **Step 1: Write the failing unit tests**

Create `tests/test_yolo_inference.py`:

```python
import argparse
import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace

from scripts import test_yolo


class FakeCoordinates(list):
    def tolist(self):
        return list(self)


class FakeModel:
    def __init__(self, results):
        self.results = results
        self.predict_kwargs = None

    def predict(self, **kwargs):
        self.predict_kwargs = kwargs
        return self.results


class YoloInferenceTest(unittest.TestCase):
    def test_default_model_is_trained_best_weights(self):
        args = test_yolo.build_parser().parse_args(["image.jpg"])

        self.assertEqual(
            test_yolo.resolve_project_path(args.model),
            test_yolo.DEFAULT_MODEL,
        )

    def test_resolves_relative_path_from_project_root(self):
        resolved = test_yolo.resolve_project_path("images/example.jpg")

        self.assertEqual(
            resolved,
            (test_yolo.PROJECT_ROOT / "images/example.jpg").resolve(),
        )

    def test_rejects_confidence_outside_zero_to_one(self):
        with self.assertRaises(argparse.ArgumentTypeError):
            test_yolo.parse_confidence("-0.1")
        with self.assertRaises(argparse.ArgumentTypeError):
            test_yolo.parse_confidence("1.1")

    def test_main_rejects_missing_source_before_loading_model(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            model_path = Path(temporary_directory) / "best.pt"
            model_path.touch()
            stderr = io.StringIO()

            with redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
                test_yolo.main(
                    [
                        str(Path(temporary_directory) / "missing.jpg"),
                        "--model",
                        str(model_path),
                    ]
                )

        self.assertEqual(raised.exception.code, 2)
        self.assertIn("找不到輸入來源", stderr.getvalue())

    def test_runs_prediction_and_prints_detection_summary(self):
        box = SimpleNamespace(
            cls=[1],
            conf=[0.875],
            xyxy=[FakeCoordinates([10.0, 20.0, 30.0, 40.0])],
        )
        results = [
            SimpleNamespace(
                path="sample.jpg",
                boxes=[box],
                names={1: "bed"},
            )
        ]
        fake_model = FakeModel(results)
        created_model_paths = []

        def fake_factory(model_path):
            created_model_paths.append(model_path)
            return fake_model

        model_path = Path("model.pt")
        source_path = Path("sample.jpg")
        output_path = Path("runs/detect/predict_test")

        actual_results = test_yolo.run_prediction(
            model_path=model_path,
            source_path=source_path,
            output_path=output_path,
            confidence=0.25,
            device="cpu",
            yolo_factory=fake_factory,
        )
        stdout = io.StringIO()
        processed_count, detection_count = test_yolo.summarize_results(
            actual_results,
            output=stdout,
        )

        self.assertEqual(created_model_paths, [str(model_path)])
        self.assertEqual(
            fake_model.predict_kwargs,
            {
                "source": str(source_path),
                "conf": 0.25,
                "save": True,
                "project": str(output_path.parent),
                "name": output_path.name,
                "exist_ok": True,
                "verbose": False,
                "device": "cpu",
            },
        )
        self.assertEqual((processed_count, detection_count), (1, 1))
        self.assertIn("sample.jpg", stdout.getvalue())
        self.assertIn("bed", stdout.getvalue())
        self.assertIn("0.8750", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Run the test to verify it fails**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_yolo_inference -v
```

Expected: FAIL with `ImportError: cannot import name 'test_yolo' from 'scripts'` because the CLI module does not exist yet.

- [x] **Step 3: Implement the minimal inference CLI**

Create `scripts/test_yolo.py`:

```python
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence, TextIO


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = PROJECT_ROOT / "runs/detect/house_v1/weights/best.pt"
DEFAULT_OUTPUT = PROJECT_ROOT / "runs/detect/predict_test"


def parse_confidence(value: str) -> float:
    try:
        confidence = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("信心門檻必須是數字") from error

    if not 0.0 <= confidence <= 1.0:
        raise argparse.ArgumentTypeError("信心門檻必須介於 0 與 1 之間")
    return confidence


def resolve_project_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path.resolve()
    return (PROJECT_ROOT / path).resolve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="使用訓練完成的 YOLO26n 模型偵測圖片、資料夾或影片。",
    )
    parser.add_argument("source", help="圖片、圖片資料夾或影片路徑")
    parser.add_argument(
        "--model",
        default="runs/detect/house_v1/weights/best.pt",
        help="模型權重路徑（預設：%(default)s）",
    )
    parser.add_argument(
        "--conf",
        type=parse_confidence,
        default=0.25,
        help="信心門檻，範圍 0 到 1（預設：%(default)s）",
    )
    parser.add_argument(
        "--device",
        help="推論裝置，例如 cpu、0；省略時由 Ultralytics 自動選擇",
    )
    parser.add_argument(
        "--output",
        default="runs/detect/predict_test",
        help="標註結果輸出目錄（預設：%(default)s）",
    )
    return parser


def run_prediction(
    *,
    model_path: Path,
    source_path: Path,
    output_path: Path,
    confidence: float,
    device: str | None,
    yolo_factory: Callable[[str], Any] | None = None,
) -> Iterable[Any]:
    if yolo_factory is None:
        from ultralytics import YOLO

        yolo_factory = YOLO

    model = yolo_factory(str(model_path))
    predict_options: dict[str, Any] = {
        "source": str(source_path),
        "conf": confidence,
        "save": True,
        "project": str(output_path.parent),
        "name": output_path.name,
        "exist_ok": True,
        "verbose": False,
    }
    if device is not None:
        predict_options["device"] = device
    return model.predict(**predict_options)


def summarize_results(
    results: Iterable[Any],
    *,
    output: TextIO = sys.stdout,
) -> tuple[int, int]:
    processed_count = 0
    detection_count = 0

    for result in results:
        processed_count += 1
        boxes = result.boxes if result.boxes is not None else []
        result_detection_count = len(boxes)
        detection_count += result_detection_count
        print(f"\n{result.path}: {result_detection_count} 個偵測", file=output)

        for box in boxes:
            class_id = int(box.cls[0])
            confidence = float(box.conf[0])
            coordinates = [float(value) for value in box.xyxy[0].tolist()]
            class_name = result.names[class_id]
            coordinate_text = ", ".join(f"{value:.1f}" for value in coordinates)
            print(
                f"  - {class_name}: confidence={confidence:.4f}, "
                f"box=({coordinate_text})",
                file=output,
            )

    return processed_count, detection_count


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    model_path = resolve_project_path(args.model)
    source_path = resolve_project_path(args.source)
    output_path = resolve_project_path(args.output)

    if not model_path.is_file():
        parser.error(f"找不到模型權重：{model_path}")
    if not source_path.exists():
        parser.error(f"找不到輸入來源：{source_path}")

    try:
        results = run_prediction(
            model_path=model_path,
            source_path=source_path,
            output_path=output_path,
            confidence=args.conf,
            device=args.device,
        )
        processed_count, detection_count = summarize_results(results)
    except Exception as error:
        parser.exit(status=1, message=f"推論失敗：{error}\n")

    print(
        f"\n完成：處理 {processed_count} 個來源，偵測 {detection_count} 個物件。"
    )
    print(f"標註結果：{output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [x] **Step 4: Run the unit tests and verify they pass**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_yolo_inference -v
```

Expected: `Ran 5 tests` and `OK`.

- [x] **Step 5: Verify the CLI help in the YOLO environment**

Run:

```powershell
.\.venv-yolo\Scripts\python.exe .\scripts\test_yolo.py --help
```

Expected: exit code 0; usage lists `source`, `--model`, `--conf`, `--device`, and `--output`.

- [x] **Step 6: Commit the CLI and unit tests**

```powershell
git add scripts/test_yolo.py tests/test_yolo_inference.py
git commit -m "feat: add YOLO inference test CLI"
```

### Task 2: Document and smoke-test a real prediction

**Files:**
- Modify: `ml/yolo/README.md`
- Verify: `runs/detect/predict_test/16440451_001.jpg` (generated and ignored by Git)

- [x] **Step 1: Replace the quick prediction example with the test CLI**

In `ml/yolo/README.md`, replace the existing `### 使用最佳模型推論` section through the sentence about the default output directory with:

````markdown
### 使用最佳模型推論

使用測試工具對單張圖片執行推論：

```powershell
.\.venv-yolo\Scripts\python.exe .\scripts\test_yolo.py `
  .\ml\yolo\dataset_v1\images\test\16440451_001.jpg
```

也可以傳入圖片資料夾或影片。預設載入 `runs/detect/house_v1/weights/best.pt`，並將標註結果儲存在 `runs/detect/predict_test/`。

常用選項：

```powershell
.\.venv-yolo\Scripts\python.exe .\scripts\test_yolo.py 路徑\到\圖片或影片 `
  --conf 0.4 `
  --device 0 `
  --output runs\detect\my_prediction
```

- `--conf`：信心門檻，預設 `0.25`。
- `--device`：指定 `cpu` 或 CUDA 裝置編號，例如 `0`；省略時自動選擇。
- `--model`：改用其他 `.pt` 權重。
- `--output`：指定標註結果的輸出目錄。
````

- [x] **Step 2: Re-run the unit tests after the documentation change**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_yolo_inference -v
```

Expected: `Ran 5 tests` and `OK`.

- [x] **Step 3: Run one real prediction with the trained model**

Run from the project root:

```powershell
.\.venv-yolo\Scripts\python.exe .\scripts\test_yolo.py `
  .\ml\yolo\dataset_v1\images\test\16440451_001.jpg `
  --output runs\detect\predict_test
```

Expected: exit code 0; the terminal prints the processed source, zero or more detections, a completion summary, and the absolute output directory.

- [x] **Step 4: Verify the annotated image exists**

Run:

```powershell
Get-Item .\runs\detect\predict_test\16440451_001.jpg
```

Expected: one generated JPEG file is reported. It remains untracked because `runs/` is ignored.

- [x] **Step 5: Check the complete change set**

Run:

```powershell
git diff --check
git status --short
```

Expected: no whitespace errors; only `scripts/test_yolo.py`, `tests/test_yolo_inference.py`, and `ml/yolo/README.md` are new or modified by this plan, while pre-existing unrelated worktree changes remain untouched.

- [x] **Step 6: Commit the usage documentation**

```powershell
git add ml/yolo/README.md
git commit -m "docs: explain YOLO inference testing"
```

