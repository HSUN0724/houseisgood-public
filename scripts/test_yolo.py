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
        default=DEFAULT_MODEL,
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
        default=DEFAULT_OUTPUT,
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
    detection_count = 0
    source_detection_counts: dict[str, int] = {}
    source_detection_lines: dict[str, list[str]] = {}

    for result in results:
        source_path = str(result.path)
        source_detection_counts.setdefault(source_path, 0)
        source_detection_lines.setdefault(source_path, [])
        boxes = result.boxes if result.boxes is not None else []
        result_detection_count = len(boxes)
        detection_count += result_detection_count
        source_detection_counts[source_path] += result_detection_count

        for box in boxes:
            class_id = int(box.cls[0])
            confidence = float(box.conf[0])
            coordinates = [float(value) for value in box.xyxy[0].tolist()]
            class_name = result.names[class_id]
            coordinate_text = ", ".join(f"{value:.1f}" for value in coordinates)
            source_detection_lines[source_path].append(
                f"  - {class_name}: confidence={confidence:.4f}, "
                f"box=({coordinate_text})"
            )

    for source_path, source_detection_count in source_detection_counts.items():
        print(f"\n{source_path}: {source_detection_count} 個偵測", file=output)
        for detection_line in source_detection_lines[source_path]:
            print(detection_line, file=output)

    return len(source_detection_counts), detection_count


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
