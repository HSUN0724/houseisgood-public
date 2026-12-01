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

    def test_summarizes_video_frames_as_one_source(self):
        box = SimpleNamespace(
            cls=[1],
            conf=[0.875],
            xyxy=[FakeCoordinates([10.0, 20.0, 30.0, 40.0])],
        )
        results = [
            SimpleNamespace(path="video.mp4", boxes=[box], names={1: "bed"}),
            SimpleNamespace(
                path="video.mp4",
                boxes=[box, box],
                names={1: "bed"},
            ),
        ]
        stdout = io.StringIO()

        processed_count, detection_count = test_yolo.summarize_results(
            results,
            output=stdout,
        )

        self.assertEqual((processed_count, detection_count), (1, 3))
        self.assertEqual(stdout.getvalue().count("video.mp4"), 1)
        self.assertIn("video.mp4: 3 個偵測", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
