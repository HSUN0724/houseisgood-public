"""房東背景辨識：僅使用 SQL/session、儲存與模型替身，不建立資料庫。"""

import json
import io
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.engine import Engine

from backend.config.settings import settings
from backend.detection import images, results
from backend.detection.catalog import ModelSpec
from backend.detection.registry import DetectorRegistry
from backend.models.detection import ImageDetection
from backend.models.house import HouseImage, LandlordListing
from backend.persistence.storage.seaweedfs import SeaweedFSStorage
from backend.repositories import detection_repository
from backend.repositories.detection_repository import DetectionRepository
from backend.services import landlord_detection_service as worker
from scripts import detect_house_images as batch
from scripts import landlord_detection_worker as entry


class Result:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class Session:
    def __init__(self, state):
        self.state = state
        self.pending = dict(state.cache)
        self.events = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.events.append("closed")

    def scalar(self, stmt):
        assert "house.source" in str(stmt)
        if stmt._for_update_arg is not None:
            self.events.append("row_lock")
        return 100 if self.state.owned else None

    def execute(self, stmt, params=None):
        if getattr(stmt, "is_update", False):
            assert stmt.table.name == LandlordListing.__tablename__
            values = stmt.compile().params
            assert set(values) - {"analysis_status_1"} == {"analysis_status", "analysis_run_id", "house_id_1"}
            if "analysis_status_1" in values and self.state.analysis_status not in values["analysis_status_1"]:
                return Result([])
            self.state.analysis_status = values["analysis_status"]
            self.state.analysis_run_id = values["analysis_run_id"]
            return Result([])
        if stmt is detection_repository._UPSERT:
            previous = self.pending.get((params["run_id"], params["storage_key"]), {})
            self.pending[(params["run_id"], params["storage_key"])] = {
                **params, "attempts": previous.get("attempts", 0) + 1,
            }
            return Result([])
        if params and "key" in params:
            assert "pg_advisory_xact_lock" in str(stmt)
            self.events.append(params["key"])
            return Result([])
        entity = stmt.column_descriptions[0]["entity"]
        if entity is HouseImage:
            return Result(list(self.state.images))
        assert entity is ImageDetection
        values = stmt.compile().params
        return Result([(key, record["status"]) for (run_id, key), record in self.pending.items()
                       if run_id == values["run_id_1"] and key in values["storage_key_1"]])

    def commit(self):
        self.events.append("commit")
        self.state.cache = dict(self.pending)


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch):
    def forbidden(*_, **__):
        pytest.fail("不得連線正式 DB、SeaweedFS 或載入真實模型")
    monkeypatch.setattr(Engine, "connect", forbidden)
    for method in ("put", "get", "delete"):
        monkeypatch.setattr(SeaweedFSStorage, method, forbidden)
    monkeypatch.setattr(batch, "DetectorRegistry", forbidden)
    monkeypatch.setattr(worker.subprocess, "run", forbidden)
    monkeypatch.setattr(settings, "detection_enabled", True)
    monkeypatch.setattr(settings, "landlord_detection_python", None)


@pytest.fixture
def context(monkeypatch):
    state = SimpleNamespace(images=[(0, "landlord/100/a.jpg"), (1, "landlord/100/b.jpg")],
                            cache={}, owned=True, sessions=[], analysis_status="pending", publication_status="published")
    def session_factory():
        session = Session(state)
        state.sessions.append(session)
        return session
    state.factory = Mock(side_effect=session_factory)
    monkeypatch.setattr(worker, "SessionLocal", state.factory)
    state.registry = Mock()
    state.registry.resolve_spec.return_value = SimpleNamespace(id="yolo26m", weights="yolo26m_best.pt")
    state.result = SimpleNamespace(image_width=8, image_height=8, inference_ms=5.5, detections=[
        SimpleNamespace(label_en="refrigerator", confidence=0.9, box=[0, 0, 8, 8]),
    ])
    state.registry.predict_batch.return_value = [state.result]
    monkeypatch.setattr(worker, "get_registry", Mock(return_value=state.registry))
    state.storage = Mock()
    state.storage_factory = Mock(return_value=state.storage)
    monkeypatch.setattr(worker, "create_seaweedfs_storage", state.storage_factory)
    state.sha = Mock(return_value="test-weights-sha")
    monkeypatch.setattr(results, "weights_sha256", state.sha)
    state.ensure = Mock()
    monkeypatch.setattr(DetectionRepository, "ensure_run", state.ensure)
    state.decode = Mock(return_value=SimpleNamespace(image=object(), width=8, height=8, error=None))
    monkeypatch.setattr(images, "decode_one", state.decode)
    state.project = Mock()
    monkeypatch.setattr(worker, "project_house", state.project)
    monkeypatch.setattr(worker, "load_thresholds", Mock(return_value={"refrigerator": 0.4}))
    return state


def run(state):
    worker.analyze_landlord_images(100, tuple(sorted(key for _, key in state.images)))


def test_disabled_stops_before_session_storage_or_registry(context, monkeypatch):
    monkeypatch.setattr(settings, "detection_enabled", False)
    run(context)
    context.factory.assert_not_called()
    worker.get_registry.assert_not_called()
    context.storage_factory.assert_not_called()


def test_success_uses_yolo26m_separate_session_and_existing_result_format(context):
    run(context)
    context.registry.resolve_spec.assert_called_once_with("yolo26m")
    assert context.registry.predict_batch.call_count == 2
    assert len(context.cache) == 2
    assert all(record["status"] == "done" for record in context.cache.values())
    assert json.loads(next(iter(context.cache.values()))["detections"]) == [
        {"label": "refrigerator", "conf": 0.9, "box": [0.0, 0.0, 8.0, 8.0]}
    ]
    context.project.assert_called_once()
    assert context.analysis_status == "done"
    assert context.analysis_run_id == next(iter(context.cache))[0]
    assert context.publication_status == "published"
    assert context.project.call_args.args[2] == 100
    assert "row_lock" in context.sessions[0].events
    assert "landlord-detection:100" in context.sessions[0].events
    context.storage.put.assert_not_called()
    context.storage.delete.assert_not_called()


def test_duplicate_or_reordered_photos_do_not_load_images_or_infer_again(context):
    run(context)
    context.registry.predict_batch.reset_mock()
    context.storage_factory.reset_mock()
    context.decode.reset_mock()
    context.images.reverse()
    run(context)
    context.registry.predict_batch.assert_not_called()
    context.storage_factory.assert_not_called()
    context.decode.assert_not_called()
    assert len(context.sessions) == 2 and context.sessions[0] is not context.sessions[1]


def test_add_replace_and_delete_only_process_new_keys(context):
    run(context)
    context.registry.predict_batch.reset_mock()
    context.images.append((2, "landlord/100/c.png"))
    run(context)
    assert context.registry.predict_batch.call_count == 1
    context.images[1] = (1, "landlord/100/replacement.webp")
    run(context)
    assert context.registry.predict_batch.call_count == 2
    context.registry.predict_batch.reset_mock()
    context.project.reset_mock()
    context.images = [context.images[0]]
    run(context)
    context.registry.predict_batch.assert_not_called()
    context.project.assert_called_once()


@pytest.mark.parametrize("failure", ["model", "decode", "storage"])
def test_failures_are_recorded_without_projection_or_deleting_photos(context, failure):
    if failure == "model":
        context.registry.predict_batch.side_effect = RuntimeError("mock model failed")
    elif failure == "decode":
        context.decode.return_value.error = "mock image decode failed"
    else:
        context.storage_factory.side_effect = RuntimeError("mock storage unavailable")
    original = list(context.images)
    run(context)
    assert context.images == original
    assert len(context.cache) == 2
    assert all(row["status"] == "failed" and row["error"] for row in context.cache.values())
    context.project.assert_not_called()
    assert context.analysis_status == "failed"
    assert context.publication_status == "published"
    context.storage.delete.assert_not_called()


def test_failed_images_can_be_retried_but_successful_images_are_skipped(context):
    context.registry.predict_batch.side_effect = [[context.result], RuntimeError("one failed")]
    run(context)
    assert sorted(row["status"] for row in context.cache.values()) == ["done", "failed"]
    context.registry.predict_batch.reset_mock(side_effect=True)
    context.registry.predict_batch.return_value = [context.result]
    run(context)
    context.registry.predict_batch.assert_called_once()
    assert all(row["status"] == "done" for row in context.cache.values())
    assert sorted(row["attempts"] for row in context.cache.values()) == [1, 2]
    context.project.assert_called_once()


def test_stale_work_before_start_does_not_read_storage_or_load_model(context):
    worker.analyze_landlord_images(100, ("landlord/100/old.jpg",))
    worker.get_registry.assert_not_called()
    context.storage_factory.assert_not_called()
    context.ensure.assert_not_called()


def test_photos_changed_during_inference_cannot_overwrite_latest_vision(context):
    def predict(*_, **__):
        context.images = [(0, "landlord/100/new.jpg")]
        return [context.result]
    context.registry.predict_batch.side_effect = predict
    run(context)
    context.project.assert_not_called()
    assert context.images == [(0, "landlord/100/new.jpg")]
    assert context.analysis_status == "pending"


def test_only_landlord_records_are_processed(context):
    context.owned = False
    run(context)
    context.ensure.assert_not_called()
    context.registry.predict_batch.assert_not_called()


def test_new_weights_profile_gets_new_run_and_does_not_overwrite_old_cache(context):
    run(context)
    previous_ids = {run_id for run_id, _ in context.cache}
    context.sha.return_value = "different-weights-sha"
    context.registry.predict_batch.reset_mock()
    run(context)
    assert context.registry.predict_batch.call_count == 2
    assert len({run_id for run_id, _ in context.cache} - previous_ids) == 1
    assert len(context.cache) == 4
    assert context.registry.predict_batch.call_args.kwargs["weights_sha256"] == "different-weights-sha"


def test_registry_reuses_same_weights_and_reloads_only_when_version_changes(monkeypatch, tmp_path):
    from backend.detection import registry as registry_module
    result = SimpleNamespace(detections=[])
    detector = SimpleNamespace(predict_batch=Mock(return_value=[result]))
    factory = Mock(return_value=detector)
    monkeypatch.setitem(registry_module.BACKENDS, "test", factory)
    registry = DetectorRegistry(tmp_path, "cpu", 1, [ModelSpec("test", "test", "test.pt", backend="test")])
    monkeypatch.setattr(registry, "_weights_present", lambda _: True)
    registry.predict_batch("test", [object()], 0.25, weights_sha256="first")
    registry.predict_batch("test", [object()], 0.25, weights_sha256="first")
    assert factory.call_count == 1
    registry.predict_batch("test", [object()], 0.25, weights_sha256="second")
    assert factory.call_count == 2
    registry.predict_batch("test", [object()], 0.25)  # 舊呼叫方式仍可沿用。
    assert factory.call_count == 2


def test_setup_failure_is_logged_and_does_not_escape_background_task(context, monkeypatch):
    context.sha.side_effect = FileNotFoundError("mock missing weights")
    log = Mock()
    monkeypatch.setattr(worker, "logger", log)
    run(context)
    assert not context.cache
    log.exception.assert_called_once()
    assert context.analysis_status == "failed"
    context.storage_factory.assert_not_called()


@pytest.mark.parametrize("status", ["unpublished", "published", "withdrawn"])
def test_background_analysis_does_not_change_publication(context, status):
    context.publication_status = status
    run(context)
    assert context.analysis_status == "done"
    assert context.publication_status == status


def test_stale_setup_failure_does_not_mark_new_photos_failed(context):
    def fail(*_):
        context.images = [(0, "landlord/100/new.jpg")]
        raise FileNotFoundError("mock missing weights")
    context.sha.side_effect = fail
    run(context)
    assert context.analysis_status == "pending"


def test_external_python_receives_exact_job_and_effective_settings(context, monkeypatch):
    from pydantic import SecretStr
    python = "/tmp/wow-yolo-intel-venv/bin/python"
    monkeypatch.setattr(settings, "landlord_detection_python", python)
    monkeypatch.setattr(settings, "detection_default_model", "yolo26n")
    monkeypatch.setattr(settings, "detection_device", "cpu")
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "database_url", "sqlite://")
    monkeypatch.setattr(settings, "s3_endpoint", "https://storage.invalid")
    monkeypatch.setattr(settings, "s3_secret_access_key", SecretStr("mock-secret"))
    runner = Mock()
    monkeypatch.setattr(worker.subprocess, "run", runner)
    run(context)
    args, kwargs = runner.call_args
    assert args[0] == [python, "-B", "-m", "scripts.landlord_detection_worker"]
    assert json.loads(kwargs["input"]) == {"house_id": 100, "expected_keys": [key for _, key in context.images]}
    assert kwargs["check"] is True and kwargs["text"] is True
    assert kwargs["timeout"] == settings.landlord_detection_timeout_seconds
    assert kwargs["cwd"] == worker.PROJECT_ROOT
    env = kwargs["env"]
    assert env["DATABASE_URL"] == "sqlite://"
    assert env["S3_ENDPOINT"] == "https://storage.invalid"
    assert env["S3_SECRET_ACCESS_KEY"] == "mock-secret"
    assert env["DETECTION_DEFAULT_MODEL"] == "yolo26m"
    assert env["DETECTION_DEVICE"] == "cpu"
    assert env["DETECTION_WARMUP"] == env["DEBUG"] == "false"
    assert env["DETECTION_ENABLED"] == "true"
    context.factory.assert_not_called()  # 真正的 session 由子程序獨立建立。
    worker.get_registry.assert_not_called()


@pytest.mark.parametrize("error", [FileNotFoundError("missing Python"),
    subprocess.CalledProcessError(1, ["mock-python"]),
    subprocess.TimeoutExpired(["mock-python"], 1)])
def test_external_launch_errors_mark_failed_and_keep_saved_data(context, monkeypatch, error):
    monkeypatch.setattr(settings, "landlord_detection_python", "/missing/python")
    monkeypatch.setattr(worker.subprocess, "run", Mock(side_effect=error))
    original = list(context.images)
    run(context)
    assert context.analysis_status == "failed"
    assert context.images == original and context.publication_status == "published"
    context.project.assert_not_called()
    context.storage_factory.assert_not_called()


@pytest.mark.parametrize("change", ["photos", "completed"])
def test_external_failure_cannot_overwrite_a_newer_job(context, monkeypatch, change):
    monkeypatch.setattr(settings, "landlord_detection_python", "/mock/python")
    def timeout(*args, **kwargs):
        if change == "photos":
            context.images = [(0, "landlord/100/new.jpg")]
        else:
            context.analysis_status = "done"
            context.analysis_run_id = "newer-run"
        raise subprocess.TimeoutExpired(args[0], 1)
    monkeypatch.setattr(worker.subprocess, "run", timeout)
    run(context)
    assert context.analysis_status == ("pending" if change == "photos" else "done")
    if change == "completed":
        assert context.analysis_run_id == "newer-run"
    context.project.assert_not_called()


def test_disabled_never_launches_external_python(context, monkeypatch):
    monkeypatch.setattr(settings, "landlord_detection_python", "/mock/python")
    monkeypatch.setattr(settings, "detection_enabled", False)
    run(context)  # subprocess.run 替身預設禁止任何啟動。
    context.factory.assert_not_called()


def test_child_entry_uses_existing_worker_without_recursive_dispatch(context, monkeypatch):
    monkeypatch.setattr(settings, "landlord_detection_python", "/mock/python")
    monkeypatch.setattr(entry.sys, "stdin", io.StringIO(json.dumps({
        "house_id": 100, "expected_keys": [key for _, key in context.images],
    })))
    entry.main()
    assert context.analysis_status == "done"
    context.registry.resolve_spec.assert_called_once_with("yolo26m")
    assert context.registry.predict_batch.call_count == 2


@pytest.mark.parametrize("payload", [
    {"house_id": True, "expected_keys": ["one"]},
    {"house_id": 100, "expected_keys": []},
    {"house_id": 100, "expected_keys": ["one", "one"]},
    {"house_id": 100, "expected_keys": [None]},
])
def test_child_rejects_invalid_job_before_accessing_services(context, monkeypatch, payload):
    monkeypatch.setattr(entry.sys, "stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(ValueError):
        entry.main()
    context.factory.assert_not_called()
