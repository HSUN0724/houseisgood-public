"""合法合成圖與模型替身；禁止資料庫、SeaweedFS、真實模型呼叫。"""
import json
from pathlib import Path
import socket
import sys
import threading
from types import SimpleNamespace as NS
from unittest.mock import Mock

import numpy as np
from PIL import Image
import pytest
from sqlalchemy.engine import Engine

from backend.config.settings import settings
from backend.services import landlord_nsfw_service as safety
from scripts import landlord_nsfw_worker as worker

REAL_CLASSIFY = safety.classify


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(Engine, "connect", Mock(side_effect=AssertionError("no DB")))
    monkeypatch.setattr(settings, "landlord_nsfw_enabled", True)
    monkeypatch.setattr(settings, "landlord_nsfw_python", "/tmp/nsfw-only/bin/python")
    weights = tmp_path / "weights.h5"
    weights.write_bytes(b"mock weights, never loaded")
    monkeypatch.setattr(settings, "landlord_nsfw_model_path", weights)
    monkeypatch.setattr(settings, "landlord_nsfw_socket", tmp_path / "nsfw.sock")
    monkeypatch.setattr(settings, "landlord_nsfw_start_timeout_seconds", 0.5)
    monkeypatch.setattr(safety, "classify", Mock(side_effect=AssertionError("no real model")))


def test_disabled_or_no_new_photos_never_starts_model(monkeypatch):
    monkeypatch.setattr(settings, "landlord_nsfw_enabled", False)
    safety.review_uploads([(b"image", "image/png")])
    monkeypatch.setattr(settings, "landlord_nsfw_enabled", True)
    safety.review_uploads([])
    safety.classify.assert_not_called()


def test_entire_batch_reviewed_using_private_temporary_files_and_cleaned(monkeypatch):
    paths = []

    def classify(images, timeout):
        paths.extend(images)
        assert [Path(path).read_bytes() for path in images] == [b"one", b"two"]
        assert timeout == settings.landlord_nsfw_timeout_seconds
        return ["sfw", "sfw"]

    monkeypatch.setattr(safety, "classify", classify)
    safety.review_uploads([(b"one", "image/png"), (b"two", "image/png")])
    assert all(not Path(path).exists() for path in paths)


def test_nsfw_label_rejects_batch_and_retains_photo_index(monkeypatch):
    monkeypatch.setattr(safety, "classify", Mock(return_value=["sfw", "nsfw"]))
    with pytest.raises(safety.PhotoRejected) as caught:
        safety.review_uploads([(b"one", "image/png"), (b"two", "image/png")])
    assert caught.value.index == 1


def test_worker_timeout_cannot_exceed_upload_review_budget(monkeypatch):
    monkeypatch.setattr(settings, "landlord_nsfw_timeout_seconds", 600)
    runner = Mock(return_value=["sfw"])
    monkeypatch.setattr(safety, "classify", runner)
    safety.review_uploads([(b"photo", "image/png")])
    assert runner.call_args.args[1] == 180
    assert safety.review_timeout() == 180


@pytest.mark.parametrize("output", [None, "sfw", [], ["sfw", "nsfw"], ["sfw", "unknown"], [1, 2]])
def test_malformed_model_response_fails_closed(monkeypatch, output):
    monkeypatch.setattr(safety, "classify", Mock(return_value=output))
    with pytest.raises(safety.SafetyUnavailable):
        safety.review_uploads([(b"one", "image/png")])


@pytest.mark.parametrize("error", [TimeoutError("timeout"), RuntimeError("worker died"), OSError("missing socket")])
def test_model_load_timeout_and_inference_errors_fail_closed(monkeypatch, error):
    monkeypatch.setattr(safety, "classify", Mock(side_effect=error))
    with pytest.raises(safety.SafetyUnavailable):
        safety.review_uploads([(b"one", "image/png")])


def test_missing_weights_does_not_start_the_daemon(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "landlord_nsfw_model_path", tmp_path / "missing.h5")
    with pytest.raises(safety.SafetyUnavailable):
        safety.review_uploads([(b"one", "image/png")])
    safety.classify.assert_not_called()


def test_review_talks_to_the_daemon_over_the_unix_socket(monkeypatch, tmp_path):
    """真正的 socket 往返：常駐程序只回標籤，檔名由 API 端建立後自動清除。"""
    socket_path = tmp_path / "nsfw.sock"
    received = []
    ready = threading.Event()

    def serve():
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(socket_path))
        server.listen(1)
        ready.set()
        try:
            connection, _ = server.accept()
            with connection:
                buffer = b""
                while b"\n" not in buffer:
                    chunk = connection.recv(4096)
                    if not chunk:
                        break
                    buffer += chunk
                payload = json.loads(buffer.split(b"\n", 1)[0])
                received.append([Path(path).read_bytes() for path in payload["images"]])
                connection.sendall(b'{"labels": ["sfw", "nsfw"]}\n')
        finally:
            server.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    assert ready.wait(5)
    monkeypatch.setattr(safety, "classify", REAL_CLASSIFY)
    with pytest.raises(safety.PhotoRejected) as caught:
        safety.review_uploads([(b"one", "image/png"), (b"two", "image/png")])
    thread.join(5)
    assert caught.value.index == 1
    assert received == [[b"one", b"two"]]


def test_daemon_start_failure_fails_closed(monkeypatch):
    monkeypatch.setattr(safety, "_connect", Mock(side_effect=OSError("no socket")))
    dead = Mock()
    dead.poll.return_value = 1
    dead.returncode = 1
    monkeypatch.setattr(safety, "_spawn_daemon", Mock(return_value=dead))
    with pytest.raises(safety.SafetyUnavailable):
        safety.review_uploads([(b"one", "image/png")])


def test_daemon_pads_small_batches_to_one_warm_shape(monkeypatch):
    """1–4 張一律補成 4 張，讓常見上傳共用同一張計算圖；多出的標籤會截掉。"""
    from scripts import nsfw_daemon

    seen = []

    def classify(model, images):
        seen.append(list(images))
        return [{"label": "sfw"} for _ in images]

    monkeypatch.setattr(nsfw_daemon, "classify", classify)
    reply, _ = nsfw_daemon.handle({"images": ["a", "b"]}, object())
    assert reply == {"labels": ["sfw", "sfw"]}
    assert seen == [["a", "b", "b", "b"]]
    reply, _ = nsfw_daemon.handle({"images": ["a", "b", "c", "d", "e"]}, object())
    assert reply == {"labels": ["sfw"] * 5}
    assert seen[-1] == ["a", "b", "c", "d", "e"]


def test_worker_uses_original_preprocessing_and_argmax_without_a_new_threshold(monkeypatch, tmp_path):
    path = tmp_path / "image.png"
    Image.new("RGB", (8, 8)).save(path)
    weights = tmp_path / "weights.h5"; weights.write_bytes(b"mock")
    model = Mock()
    model.predict.return_value = np.array([[.9, .1], [.1, .9]])
    preprocess = Mock(return_value=np.zeros((224, 224, 3)))
    make = Mock(return_value=model)
    monkeypatch.setitem(sys.modules, "opennsfw2", NS(make_open_nsfw_model=make, preprocess_image=preprocess, Preprocessing=NS(YAHOO="original")))
    result = worker.predict([str(path), str(path)], str(weights))
    assert [item["label"] for item in result] == ["sfw", "nsfw"]
    assert all(call.args[1] == "original" for call in preprocess.call_args_list)
    make.assert_called_once_with(weights_path=None)
    model.load_weights.assert_called_once_with(str(weights))
    model.load_weights.side_effect = OSError("bad weights")
    with pytest.raises(OSError): worker.predict([str(path)], str(weights))


@pytest.mark.parametrize("output", [np.array([[np.nan, 0]]), np.array([[.1, .1]]), np.array([[1, 0, 0]])])
def test_invalid_probabilities_are_not_accepted(monkeypatch, tmp_path, output):
    path = tmp_path / "image.png"; Image.new("RGB", (8, 8)).save(path)
    weights = tmp_path / "weights.h5"; weights.write_bytes(b"mock")
    model = Mock(); model.predict.return_value = output
    monkeypatch.setitem(sys.modules, "opennsfw2", NS(make_open_nsfw_model=lambda **kwargs: model,
        preprocess_image=lambda *args: np.zeros((224,224,3)), Preprocessing=NS(YAHOO="original")))
    with pytest.raises(ValueError): worker.predict([str(path)], str(weights))
