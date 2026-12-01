r"""Build a YOLO detection dataset from a Label Studio JSON export and local images.

Example (PowerShell):
  .\.venv-yolo\Scripts\python.exe prepare_yolo_dataset.py `
    --annotations C:\Users\Shay\Desktop\fin_project\project-2-at-2026-10-07-09-44-af568340.json `
    --images C:\Users\Shay\Desktop\fin_project\images\images `
    --output C:\Users\Shay\Desktop\fin_project\yolo_dataset
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def get_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument(
        "--test-ratio",
        type=float,
        default=0.0,
        help="Fraction of property groups reserved for a separate test set.",
    )
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def source_filename(task: dict) -> str:
    source = task["data"]["image"]
    return Path(urlparse(source).path).name


def property_id(task: dict) -> str:
    """Use the S3 path's listing id; fall back to the filename prefix."""
    source = task["data"]["image"]
    parts = [part for part in urlparse(source).path.split("/") if part]
    if len(parts) >= 2:
        return parts[-2]
    return source_filename(task).split("_", 1)[0]


def newest_annotation(task: dict) -> dict | None:
    valid = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
    if not valid:
        return None
    return max(valid, key=lambda a: (a.get("updated_at", ""), a.get("id", 0)))


def yolo_line(result: dict, class_id: int) -> str | None:
    value = result.get("value", {})
    x, y = value.get("x"), value.get("y")
    width, height = value.get("width"), value.get("height")
    if any(v is None for v in (x, y, width, height)) or width <= 0 or height <= 0:
        return None
    # Label Studio stores x/y/width/height as percent values.  Clamp to valid YOLO range.
    center_x = min(1.0, max(0.0, (x + width / 2) / 100))
    center_y = min(1.0, max(0.0, (y + height / 2) / 100))
    width = min(1.0, max(0.0, width / 100))
    height = min(1.0, max(0.0, height / 100))
    return f"{class_id} {center_x:.6f} {center_y:.6f} {width:.6f} {height:.6f}"


def link_or_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)


def main() -> None:
    args = get_args()
    if not args.annotations.is_file():
        raise SystemExit(f"Annotation JSON not found: {args.annotations}")
    if not args.images.is_dir():
        raise SystemExit(f"Image directory not found: {args.images}")
    if not 0 < args.val_ratio < 1:
        raise SystemExit("--val-ratio must be between 0 and 1")
    if not 0 <= args.test_ratio < 1 or args.val_ratio + args.test_ratio >= 1:
        raise SystemExit("--val-ratio plus --test-ratio must be greater than 0 and less than 1")

    tasks = json.loads(args.annotations.read_text(encoding="utf-8-sig"))
    if not isinstance(tasks, list):
        raise SystemExit("Expected a Label Studio JSON export containing a list of tasks")

    # An image can have multiple annotations if it was re-labelled. Keep only the latest one.
    selected = [(task, newest_annotation(task)) for task in tasks]
    selected = [(task, annotation) for task, annotation in selected if annotation]

    labels = sorted(
        {
            result["value"]["rectanglelabels"][0]
            for _, annotation in selected
            for result in annotation.get("result", [])
            if result.get("type") == "rectanglelabels"
            and result.get("value", {}).get("rectanglelabels")
        },
        key=str.casefold,
    )
    label_ids = {label: index for index, label in enumerate(labels)}

    groups = sorted({property_id(task) for task, _ in selected})
    group_set = set(groups)
    random.Random(args.seed).shuffle(groups)
    test_count = round(len(groups) * args.test_ratio)
    val_count = round(len(groups) * args.val_ratio)
    test_groups = set(groups[:test_count])
    val_groups = set(groups[test_count : test_count + val_count])

    if args.output.exists() and any(args.output.iterdir()):
        raise SystemExit(f"Output directory is not empty: {args.output}")
    args.output.mkdir(parents=True, exist_ok=True)

    counts: Counter[str] = Counter()
    missing: list[str] = []
    skipped_results = 0
    for task, annotation in selected:
        filename = source_filename(task)
        image = args.images / filename
        if not image.is_file() or image.suffix.lower() not in IMAGE_EXTENSIONS:
            missing.append(filename)
            continue

        lines = []
        for result in annotation.get("result", []):
            values = result.get("value", {}).get("rectanglelabels", [])
            if result.get("type") != "rectanglelabels" or not values:
                continue
            line = yolo_line(result, label_ids[values[0]])
            if line:
                lines.append(line)
                counts[values[0]] += 1
            else:
                skipped_results += 1
        if not lines:
            continue

        group = property_id(task)
        split = "test" if group in test_groups else "val" if group in val_groups else "train"
        destination_image = args.output / "images" / split / filename
        destination_label = args.output / "labels" / split / f"{Path(filename).stem}.txt"
        link_or_copy(image, destination_image)
        destination_label.parent.mkdir(parents=True, exist_ok=True)
        destination_label.write_text("\n".join(lines) + "\n", encoding="utf-8")

    yaml_lines = [
        f"path: {args.output.as_posix()}",
        "train: images/train",
        "val: images/val",
        *(["test: images/test"] if test_groups else []),
        "names:",
        *[f"  {index}: {json.dumps(label, ensure_ascii=False)}" for index, label in enumerate(labels)],
        "",
    ]
    (args.output / "data.yaml").write_text("\n".join(yaml_lines), encoding="utf-8")
    (args.output / "classes.txt").write_text("\n".join(labels) + "\n", encoding="utf-8")

    train_images = list((args.output / "images" / "train").glob("*"))
    val_images = list((args.output / "images" / "val").glob("*"))
    test_images = list((args.output / "images" / "test").glob("*"))
    print(f"Classes: {len(labels)}")
    print(
        f"Properties: {len(groups)} "
        f"(train {len(group_set - val_groups - test_groups)}, "
        f"val {len(val_groups)}, test {len(test_groups)})"
    )
    print(f"Images written: train {len(train_images)}, val {len(val_images)}, test {len(test_images)}")
    print(f"Boxes written: {sum(counts.values())}; invalid boxes skipped: {skipped_results}")
    print(f"Missing images: {len(missing)}")
    if missing:
        print("Missing examples:", missing[:10])
    print("Class box counts:")
    for label in labels:
        print(f"  {label}: {counts[label]}")
    print(f"Dataset YAML: {args.output / 'data.yaml'}")


if __name__ == "__main__":
    main()
