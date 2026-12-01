import json
import tempfile
import unittest
import zipfile
from collections import Counter
from pathlib import Path

from scripts.prepare_yolo_dataset import (
    Sample,
    detect_image_suffix,
    download_image,
    parse_export,
)


class ParseYoloExportTest(unittest.TestCase):
    def test_sorts_multiple_label_entries_by_filename(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            export_path = Path(temporary_directory) / "export.zip"
            with zipfile.ZipFile(export_path, "w") as archive:
                archive.writestr("classes.txt", "bed\n")
                archive.writestr("notes.json", json.dumps({"categories": []}))
                archive.writestr("labels/2_002.txt", "0 0.5 0.5 0.2 0.2\n")
                archive.writestr("labels/1_001.txt", "0 0.5 0.5 0.2 0.2\n")

            _, samples, _ = parse_export(export_path)

            self.assertEqual([sample.stem for sample in samples], ["1_001", "2_002"])

    def test_removes_exact_duplicate_boxes(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            export_path = Path(temporary_directory) / "export.zip"
            duplicate_box = "0 0.5 0.5 0.2 0.2\n"
            with zipfile.ZipFile(export_path, "w") as archive:
                archive.writestr("classes.txt", "bed\n")
                archive.writestr("notes.json", json.dumps({"categories": []}))
                archive.writestr("labels/1_001.txt", duplicate_box * 2)

            _, samples, _ = parse_export(export_path)

            self.assertEqual(samples[0].label_text, duplicate_box)
            self.assertEqual(samples[0].class_counts, Counter({0: 1}))

    def test_detects_webp_from_file_signature(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            image_path = Path(temporary_directory) / "image.jpg"
            image_path.write_bytes(b"RIFF\x04\x00\x00\x00WEBP")

            self.assertEqual(detect_image_suffix(image_path), ".webp")

    def test_removes_stale_copy_with_wrong_image_extension(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            target_stem = Path(temporary_directory) / "123_001"
            wrong_jpg = target_stem.with_suffix(".jpg")
            correct_png = target_stem.with_suffix(".png")
            png_bytes = b"\x89PNG\r\n\x1a\n" + b"data"
            wrong_jpg.write_bytes(png_bytes)
            correct_png.write_bytes(png_bytes)
            sample = Sample("123_001", "123", "", Counter())

            _, error = download_image(sample, target_stem, "http://invalid", 1, 1)

            self.assertIsNone(error)
            self.assertFalse(wrong_jpg.exists())
            self.assertTrue(correct_png.exists())


if __name__ == "__main__":
    unittest.main()
