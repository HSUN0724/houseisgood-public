"""只用記憶體、Mock session/model；禁止連共用 DB、儲存與執行模型。"""
import json
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import Mock
from threading import Event

import numpy as np
import pytest
from sqlalchemy.engine import Engine

from backend.config.settings import settings
from backend.persistence.storage.seaweedfs import SeaweedFSStorage
from backend.repositories.landlord_repository import LandlordRepository
from backend.services import landlord_environment_service as env
from scripts import classify_renovation as renovation, classify_bathroom as bathroom


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("不可存取外部服務或執行模型")
    monkeypatch.setattr(Engine, "connect", forbidden)
    for name in ("get", "put", "delete"):
        monkeypatch.setattr(SeaweedFSStorage, name, forbidden)
    monkeypatch.setattr(env, "run_worker", Mock(side_effect=forbidden))
    monkeypatch.setattr(settings, "landlord_environment_enabled", True)
    monkeypatch.setattr(settings, "detection_enabled", True)


@pytest.fixture
def memory(monkeypatch):
    state = NS(keys=["landlord/1/a", "landlord/1/b"], data={}, records=[], row=NS(analysis_status="done", analysis_run_id="run", confirmed_facilities=["冰箱"]))
    session = Mock()
    session.scalars.return_value.all.side_effect = lambda: state.records
    monkeypatch.setattr(env, "SessionLocal", lambda: nullcontext(session))
    monkeypatch.setattr(LandlordRepository, "locked_landlord_photos",
        lambda self, id, keys: (state.row, list(enumerate(state.keys))) if set(keys) == set(state.keys) and id == 1 else (None, []))
    monkeypatch.setattr(LandlordRepository, "environment_data", lambda self, id: deepcopy(state.data))
    def save(self, id, data):
        assert id == 1
        state.data = deepcopy(data)
    monkeypatch.setattr(LandlordRepository, "save_environment_data", save)
    return state


def record(key, label=None, conf=.9, status="done"):
    return NS(storage_key=key, status=status, detections=[{"label": label, "conf": conf}] if label else [])


def test_candidate_filter_exact_labels_confidence_and_incomplete_rejection():
    keys = ["a", "b", "c", "d"]
    assert env.bathroom_candidates([record("a", "toilet", .35), record("b", "bathtub", .3499), record("c", "sink"), record("d", "bathtub")], keys) == ["a", "d"]
    with pytest.raises(ValueError, match="尚未完整"):
        env.bathroom_candidates([record("a", "toilet", status="failed")], ["a"])
    with pytest.raises(ValueError):
        env.bathroom_candidates([], ["a"])


def test_original_classification_helpers_preserve_feature_order_and_thresholds():
    inputs = []
    pipeline = NS(classes_=np.array(["premium", "basic", "standard"]), predict_proba=lambda x: inputs.append(x) or np.array([[.2, .3, .5]]))
    backbones = [NS(embed=lambda images: np.array([[1., 0.], [0., 1.]])), NS(embed=lambda images: np.array([[0., 1.], [0., 1.]]))]
    result = renovation.predict_probabilities({"pipeline": pipeline}, backbones, [["a", "b"]])
    np.testing.assert_allclose(result, [[.3, .5, .2]])
    np.testing.assert_allclose(inputs[0], [[2 ** -.5, 2 ** -.5, 0, 1]])
    pipeline = NS(classes_=np.array(["hard", "other", "not_bathroom"]), predict_proba=lambda x: np.array([[.6, .2, .2], [.5999, .3, .1001], [.4, .5, .1]]))
    rows = bathroom.predict_photos({"pipeline": pipeline}, [NS(embed=lambda images: np.ones((3, 2)))], [1, 2, 3])
    assert [row["label"] for row in rows] == ["dry_wet_separation", "bathroom_checked", "bathroom_checked"]


def test_renovation_evenly_selects_six_and_deduplicates_running_done(memory, monkeypatch):
    memory.keys = [f"landlord/1/{i}" for i in range(20)]
    model = Mock(return_value={"tier": "premium", "p_basic": .1, "p_standard": .2, "p_premium": .7, "model": "existing"})
    monkeypatch.setattr(env, "run_worker", model)
    env.analyze_part(1, memory.keys, "renovation")
    assert [p["storage_key"] for p in model.call_args.args[1]] == [memory.keys[i] for i in [0, 3, 6, 10, 13, 16]]
    assert memory.data["renovation"]["status"] == "done"
    env.analyze_part(1, memory.keys, "renovation")
    assert model.call_count == 1
    memory.data["renovation"]["status"] = "running"
    assert env.claim(1, memory.keys, "renovation") is None
    assert memory.row.confirmed_facilities == ["冰箱"]


def test_bathroom_waits_for_exact_yolo_run_and_preserves_positive_evidence(memory, monkeypatch):
    memory.records = [record(memory.keys[0], "toilet"), record(memory.keys[1])]
    model = Mock(return_value={"evidence": [{"storage_key": memory.keys[0], "label": "dry_wet_separation", "confidence": .6}], "model": "existing"})
    monkeypatch.setattr(env, "run_worker", model)
    env.analyze_part(1, memory.keys, "bathroom")
    assert model.call_args.args == ("bathroom", [{"storage_key": memory.keys[0]}])
    assert memory.data["bathroom"]["status"] == "done"
    assert memory.data["bathroom"]["evidence"][0]["confidence"] == .6


def test_yolo_failure_never_claims_absence_or_runs_bathroom_model(memory):
    memory.row.analysis_status = "failed"
    env.analyze_part(1, memory.keys, "bathroom")
    assert memory.data["bathroom"]["status"] == "failed"
    env.run_worker.assert_not_called()
    view = env.public_result(memory.row, memory.data, memory.keys, Mock())
    assert not view["bathroom"]["confirmed"]


def test_no_candidates_is_unconfirmed_not_negative(memory):
    memory.records = [record(key) for key in memory.keys]
    env.analyze_part(1, memory.keys, "bathroom")
    env.run_worker.assert_not_called()
    assert memory.data["bathroom"]["status"] == "done"
    view = env.public_result(memory.row, memory.data, memory.keys, Mock())
    assert view["bathroom"]["evidence"] == [] and not view["bathroom"]["confirmed"]


def test_model_failure_keeps_other_results_and_equipment_confirmation(memory, monkeypatch):
    memory.data = {"fingerprint": env.fingerprint(memory.keys), "bathroom": {"status": "done", "evidence": []}}
    monkeypatch.setattr(env, "run_worker", Mock(side_effect=RuntimeError("mock model failure")))
    env.analyze_part(1, memory.keys, "renovation")
    assert memory.data["renovation"]["status"] == "failed"
    assert memory.data["bathroom"]["status"] == "done"
    assert memory.row.analysis_status == "done" and memory.row.confirmed_facilities == ["冰箱"]


def test_stale_photo_and_old_token_cannot_overwrite_or_leak_results(memory):
    old = list(memory.keys)
    token, _ = env.claim(1, old, "renovation")
    memory.keys = ["landlord/1/new"]
    assert env.public_result(memory.row, memory.data, memory.keys, Mock())["renovation"]["status"] == "pending"
    fresh, _ = env.claim(1, memory.keys, "renovation")
    env.finish(1, old, "renovation", token, {"status": "done", "tier": "premium"})
    env.finish(1, memory.keys, "renovation", "stale-token", {"status": "done", "tier": "basic"})
    assert memory.data["renovation"]["token"] == fresh and memory.data["renovation"]["status"] == "running"
    env.finish(1, memory.keys, "renovation", fresh, {"status": "done", "tier": "standard"})
    assert memory.data["renovation"]["tier"] == "standard"


def test_renovation_can_run_before_yolo_finishes_bathroom_waits_and_failure_isolated(monkeypatch):
    from backend.services import landlord_photo_pipeline as pipeline
    events = []
    started = Event()
    def part(id, keys, mode):
        if mode == "renovation":
            events.append(mode); started.set()
        else:
            assert "yolo-ended" in events
            events.append(mode)
    def yolo(*_):
        assert started.wait(2)
        events.append("yolo-ended")
        raise RuntimeError("simulated yolo failure")
    monkeypatch.setattr(pipeline, "mark_equipment_started", Mock())
    monkeypatch.setattr(pipeline, "analyze_part", part)
    monkeypatch.setattr(pipeline, "analyze_landlord_images", yolo)
    pipeline.analyze_landlord_listing(1, ("a",))
    assert events == ["renovation", "yolo-ended", "bathroom"]


def test_disabled_feature_retains_original_yolo_only(monkeypatch):
    from backend.services import landlord_photo_pipeline as pipeline
    monkeypatch.setattr(settings, "landlord_environment_enabled", False)
    yolo, environment = Mock(), Mock()
    monkeypatch.setattr(pipeline, "analyze_landlord_images", yolo)
    monkeypatch.setattr(pipeline, "analyze_part", environment)
    pipeline.analyze_landlord_listing(1, ("a",))
    yolo.assert_called_once_with(1, ("a",)); environment.assert_not_called()


def test_sql_only_updates_own_environment_column():
    session = Mock()
    LandlordRepository(session).save_environment_data(62636, {"fingerprint": "test"})
    statement, params = session.execute.call_args.args
    assert str(statement) == "UPDATE wow.landlord_listing SET environment_analysis=CAST(:data AS jsonb) WHERE house_id=:id"
    assert params["id"] == 62636


def test_worker_uses_separate_python_offline_and_timeout(monkeypatch):
    monkeypatch.setattr(settings, "landlord_environment_python", "/tmp/vlm-venv/bin/python")
    process = Mock(return_value=NS(stdout='{"tier":"basic"}'))
    monkeypatch.setattr(env.subprocess, "run", process)
    # 此測試驗證真正 wrapper，而不是 autouse 的模型替身。
    from importlib import reload
    wrapper = reload(env).run_worker
    assert wrapper("renovation", [{"storage_key": "landlord/1/a"}]) == {"tier": "basic"}
    args, kwargs = process.call_args
    assert args[0][0] == "/tmp/vlm-venv/bin/python"
    assert kwargs["env"]["HF_HUB_OFFLINE"] == "1" and kwargs["env"]["TRANSFORMERS_OFFLINE"] == "1"
    assert kwargs["timeout"] == settings.landlord_environment_timeout_seconds
    assert kwargs["check"] is True


def test_migration_only_adds_nullable_jsonb_without_running_database():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).parents[1] / "alembic/versions/20261102_09_add_landlord_environment.py"
    spec = importlib.util.spec_from_file_location("environment_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    migration.op = Mock()
    migration.upgrade()
    assert migration.revision == "20261102_09" and migration.down_revision == "20261102_08"
    migration.op.add_column.assert_called_once()
    args, kwargs = migration.op.add_column.call_args
    assert args[0] == "landlord_listing" and kwargs == {"schema": "wow"}
    assert args[1].name == "environment_analysis" and args[1].nullable is True
    assert len(migration.op.mock_calls) == 1


def test_isolated_worker_reuses_backbones_and_classifier_without_real_models(monkeypatch, tmp_path):
    import io
    import sys
    from PIL import Image
    from scripts import landlord_environment_worker as worker
    from backend.persistence.storage import seaweedfs
    from scripts import train_renovation
    output = io.BytesIO()
    Image.new("RGB", (1024, 800)).save(output, "PNG")
    models = []
    class Backbone:
        def __init__(self, name, *, local_files_only):
            assert local_files_only is True
            models.append(name)
        def embed(self, images):
            assert all(image.size == (512, 400) and image.mode == "RGB" for image in images)
            return np.ones((len(images), 2))
    bundle = {"backbone": "siglip2-base+dinov2-large", "target": "tier", "all_photos": False,
              "pipeline": NS(classes_=np.array(["basic", "standard", "premium"]), predict_proba=lambda x: np.array([[.2, .7, .1]]))}
    monkeypatch.setitem(sys.modules, "joblib", NS(load=lambda path: bundle))
    monkeypatch.setattr(train_renovation, "Backbone", Backbone)
    storage = Mock()
    storage.get.return_value = output.getvalue()
    monkeypatch.setattr(seaweedfs, "create_seaweedfs_storage", lambda _: storage)
    path = tmp_path / "classifier.joblib"
    path.write_bytes(b"mock-only")
    monkeypatch.setattr(settings, "renovation_model_path", path)
    result = worker.predict("renovation", [{"storage_key": "landlord/1/test"}])
    assert result["tier"] == "standard" and result["p_standard"] == .7
    assert models == ["siglip2-base", "dinov2-large"]
    storage.get.assert_called_once_with("landlord/1/test")
    storage.put.assert_not_called()
