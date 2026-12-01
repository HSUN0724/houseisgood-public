"""Build a grouped Ultralytics YOLO dataset from a Label Studio export.

The Label Studio YOLO export used by this project contains labels but not the
remote SeaweedFS images. This script downloads the matching images, validates
and normalizes label rows, and splits data by listing ID to prevent leakage.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import random
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path


SOURCE_IMAGE_SUFFIX = ".jpg"
SUPPORTED_IMAGE_SUFFIXES = (".jpg", ".png", ".webp")
CLAMP_EPSILON = 1e-9


@dataclass(frozen=True)
class Sample:
    stem: str
    listing_id: str
    label_text: str
    class_counts: Counter[int]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--image-base-url",
        default="http://localhost:8333/rental-images/591",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=30)
    return parser.parse_args()


def parse_export(export_zip: Path) -> tuple[list[str], list[Sample], dict]:
    if not export_zip.is_file():
        raise FileNotFoundError(f"Export ZIP not found: {export_zip}")

    with zipfile.ZipFile(export_zip) as archive:
        classes = [
            line.strip()
            for line in archive.read("classes.txt").decode("utf-8-sig").splitlines()
            if line.strip()
        ]
        notes = json.loads(archive.read("notes.json").decode("utf-8-sig"))
        label_entries = sorted(
            (
                entry
                for entry in archive.infolist()
                if entry.filename.startswith("labels/")
                and entry.filename.endswith(".txt")
                and not entry.is_dir()
            ),
            key=lambda entry: entry.filename,
        )

        samples: list[Sample] = []
        seen_stems: set[str] = set()
        for entry in label_entries:
            stem = Path(entry.filename).stem
            if stem in seen_stems:
                raise ValueError(f"Duplicate label stem in export: {stem}")
            seen_stems.add(stem)

            listing_id, separator, _ = stem.partition("_")
            if not separator or not listing_id.isdigit():
                raise ValueError(f"Cannot derive listing ID from label name: {stem}")

            normalized_lines: list[str] = []
            seen_boxes: set[str] = set()
            class_counts: Counter[int] = Counter()
            raw_text = archive.read(entry).decode("utf-8-sig")
            for line_number, raw_line in enumerate(raw_text.splitlines(), start=1):
                if not raw_line.strip():
                    continue
                fields = raw_line.split()
                if len(fields) != 5:
                    raise ValueError(
                        f"{entry.filename}:{line_number}: expected 5 fields, got {len(fields)}"
                    )

                class_id = int(fields[0])
                if not 0 <= class_id < len(classes):
                    raise ValueError(
                        f"{entry.filename}:{line_number}: invalid class ID {class_id}"
                    )

                coordinates = [float(value) for value in fields[1:]]
                if any(
                    value < -CLAMP_EPSILON or value > 1.0 + CLAMP_EPSILON
                    for value in coordinates
                ):
                    raise ValueError(
                        f"{entry.filename}:{line_number}: coordinates outside [0, 1]"
                    )
                coordinates = [min(1.0, max(0.0, value)) for value in coordinates]
                normalized_line = " ".join(
                    [str(class_id), *(format(value, ".15g") for value in coordinates)]
                )
                if normalized_line in seen_boxes:
                    continue
                seen_boxes.add(normalized_line)
                normalized_lines.append(normalized_line)
                class_counts[class_id] += 1

            label_text = "\n".join(normalized_lines)
            if label_text:
                label_text += "\n"
            samples.append(
                Sample(
                    stem=stem,
                    listing_id=listing_id,
                    label_text=label_text,
                    class_counts=class_counts,
                )
            )

    if not samples:
        raise ValueError("The export does not contain any label files")
    return classes, samples, notes


def choose_grouped_split(
    samples: list[Sample], class_count: int, base_seed: int
) -> tuple[dict[str, str], int]:
    group_counts: dict[str, Counter[int]] = defaultdict(Counter)
    for sample in samples:
        group_counts[sample.listing_id].update(sample.class_counts)

    listing_ids = sorted(group_counts)
    if len(listing_ids) < 10:
        raise ValueError("At least 10 listing groups are required for an 80/10/10 split")

    val_size = max(1, round(len(listing_ids) * 0.10))
    test_size = max(1, round(len(listing_ids) * 0.10))
    train_size = len(listing_ids) - val_size - test_size
    class_group_counts = Counter()
    total_counts = Counter()
    for counts in group_counts.values():
        total_counts.update(counts)
        class_group_counts.update(counts.keys())
    eligible_for_all_splits = {
        class_id
        for class_id in range(class_count)
        if class_group_counts[class_id] >= 3
    }

    best_score: tuple[float, ...] | None = None
    best_ids: tuple[list[str], list[str], list[str]] | None = None
    best_seed = base_seed
    for candidate_seed in range(base_seed, base_seed + 20_000):
        shuffled = listing_ids.copy()
        random.Random(candidate_seed).shuffle(shuffled)
        train_ids = shuffled[:train_size]
        val_ids = shuffled[train_size : train_size + val_size]
        test_ids = shuffled[train_size + val_size :]

        split_counts: list[Counter[int]] = []
        for ids in (train_ids, val_ids, test_ids):
            counts: Counter[int] = Counter()
            for listing_id in ids:
                counts.update(group_counts[listing_id])
            split_counts.append(counts)
        train_counts, val_counts, test_counts = split_counts

        train_coverage = sum(train_counts[class_id] > 0 for class_id in range(class_count))
        both_holdout_coverage = sum(
            val_counts[class_id] > 0 and test_counts[class_id] > 0
            for class_id in eligible_for_all_splits
        )
        holdout_coverage = sum(
            val_counts[class_id] > 0 for class_id in eligible_for_all_splits
        ) + sum(test_counts[class_id] > 0 for class_id in eligible_for_all_splits)
        ratio_error = 0.0
        for class_id, total in total_counts.items():
            if total:
                ratio_error += abs(val_counts[class_id] / total - 0.10)
                ratio_error += abs(test_counts[class_id] / total - 0.10)

        score = (
            float(train_coverage),
            float(both_holdout_coverage),
            float(holdout_coverage),
            -ratio_error,
        )
        if best_score is None or score > best_score:
            best_score = score
            best_ids = (train_ids, val_ids, test_ids)
            best_seed = candidate_seed

    assert best_ids is not None
    assignment: dict[str, str] = {}
    for split, ids in zip(("train", "val", "test"), best_ids, strict=True):
        assignment.update({listing_id: split for listing_id in ids})
    return assignment, best_seed


def detect_image_suffix(path: Path) -> str | None:
    try:
        with path.open("rb") as stream:
            prefix = stream.read(12)
        if prefix.startswith(b"\xff\xd8\xff"):
            return ".jpg"
        if prefix.startswith(b"\x89PNG\r\n\x1a\n"):
            return ".png"
        if prefix.startswith(b"RIFF") and prefix[8:12] == b"WEBP":
            return ".webp"
        return None
    except OSError:
        return None


def download_image(
    sample: Sample,
    target_stem: Path,
    image_base_url: str,
    retries: int,
    timeout: int,
) -> tuple[str, str | None]:
    for suffix in SUPPORTED_IMAGE_SUFFIXES:
        existing = target_stem.with_suffix(suffix)
        if not existing.is_file() or existing.stat().st_size == 0:
            continue
        detected_suffix = detect_image_suffix(existing)
        if detected_suffix is None:
            continue
        canonical = target_stem.with_suffix(detected_suffix)
        if existing != canonical:
            if canonical.is_file() and detect_image_suffix(canonical) == detected_suffix:
                existing.unlink()
            else:
                existing.replace(canonical)
        if canonical.is_file():
            return sample.stem, None

    url = (
        f"{image_base_url.rstrip('/')}/{sample.listing_id}/"
        f"{sample.stem}{SOURCE_IMAGE_SUFFIX}"
    )
    temporary = target_stem.with_suffix(".download.part")
    last_error = "unknown error"
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "houseisgood-yolo/1.0"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                with temporary.open("wb") as output:
                    shutil.copyfileobj(response, output)
            detected_suffix = detect_image_suffix(temporary)
            if temporary.stat().st_size == 0 or detected_suffix is None:
                raise RuntimeError("response is not a supported image")
            temporary.replace(target_stem.with_suffix(detected_suffix))
            return sample.stem, None
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            last_error = str(exc)
            temporary.unlink(missing_ok=True)
            if attempt < retries:
                time.sleep(min(2**attempt, 5))
    return sample.stem, f"{url}: {last_error}"


def write_dataset(
    output: Path,
    classes: list[str],
    samples: list[Sample],
    notes: dict,
    assignment: dict[str, str],
    image_base_url: str,
    workers: int,
    retries: int,
    timeout: int,
    selected_seed: int,
    export_zip: Path,
) -> list[tuple[str, str]]:
    for split in ("train", "val", "test"):
        (output / "images" / split).mkdir(parents=True, exist_ok=True)
        (output / "labels" / split).mkdir(parents=True, exist_ok=True)

    (output / "classes.txt").write_text("\n".join(classes) + "\n", encoding="utf-8")
    (output / "notes.json").write_text(
        json.dumps(notes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    split_samples: dict[str, list[Sample]] = defaultdict(list)
    for sample in samples:
        split = assignment[sample.listing_id]
        split_samples[split].append(sample)
        label_path = output / "labels" / split / f"{sample.stem}.txt"
        label_path.write_text(sample.label_text, encoding="utf-8")

    yaml_lines = [
        f"path: {json.dumps(output.resolve().as_posix(), ensure_ascii=False)}",
        "train: images/train",
        "val: images/val",
        "test: images/test",
        "",
        "names:",
    ]
    yaml_lines.extend(
        f"  {class_id}: {json.dumps(name, ensure_ascii=False)}"
        for class_id, name in enumerate(classes)
    )
    (output / "data.yaml").write_text("\n".join(yaml_lines) + "\n", encoding="utf-8")

    jobs: list[tuple[Sample, Path]] = []
    for split, items in split_samples.items():
        for sample in items:
            jobs.append((sample, output / "images" / split / sample.stem))

    errors: list[tuple[str, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_sample = {
            executor.submit(
                download_image,
                sample,
                target,
                image_base_url,
                retries,
                timeout,
            ): sample
            for sample, target in jobs
        }
        completed = 0
        for future in concurrent.futures.as_completed(future_to_sample):
            stem, error = future.result()
            completed += 1
            if error:
                errors.append((stem, error))
            if completed % 100 == 0 or completed == len(jobs):
                print(
                    f"Downloaded/verified {completed}/{len(jobs)} images; errors={len(errors)}",
                    flush=True,
                )

    class_counts_by_split: dict[str, list[int]] = {}
    for split, items in split_samples.items():
        counts: Counter[int] = Counter()
        for sample in items:
            counts.update(sample.class_counts)
        class_counts_by_split[split] = [counts[class_id] for class_id in range(len(classes))]

    manifest = {
        "source_export": str(export_zip.resolve()),
        "image_base_url": image_base_url,
        "selected_seed": selected_seed,
        "classes": classes,
        "samples": len(samples),
        "listings": len(assignment),
        "splits": {
            split: {
                "samples": len(split_samples[split]),
                "listings": sum(1 for value in assignment.values() if value == split),
                "class_box_counts": class_counts_by_split[split],
            }
            for split in ("train", "val", "test")
        },
        "download_errors": [{"stem": stem, "error": error} for stem, error in errors],
    }
    (output / "dataset_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return errors


def main() -> int:
    args = parse_args()
    classes, samples, notes = parse_export(args.export_zip)
    assignment, selected_seed = choose_grouped_split(samples, len(classes), args.seed)
    print(
        f"Validated {len(samples)} labels across {len(set(s.listing_id for s in samples))} listings; "
        f"classes={len(classes)}; split_seed={selected_seed}",
        flush=True,
    )
    errors = write_dataset(
        output=args.output,
        classes=classes,
        samples=samples,
        notes=notes,
        assignment=assignment,
        image_base_url=args.image_base_url,
        workers=args.workers,
        retries=args.retries,
        timeout=args.timeout,
        selected_seed=selected_seed,
        export_zip=args.export_zip,
    )
    if errors:
        print(f"Dataset is incomplete: {len(errors)} image downloads failed", file=sys.stderr)
        return 1
    print(f"Dataset ready: {args.output.resolve()}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
