"""房東證據規則：純函式，不需要 session、資料庫或物件儲存。"""

from types import SimpleNamespace

import pytest

from backend.landlord import evidence

PHOTOS = ("landlord/1/a.png", "landlord/1/b.png")


def landlord(*, images=PHOTOS, status="done", run_id="run-1", confirmed=None, listing=("冰箱",)):
    house = SimpleNamespace(
        images=[SimpleNamespace(storage_key=key, media_type="photo", sort_order=index)
                for index, key in enumerate(images)],
        facilities=[SimpleNamespace(tag=tag, source="listing") for tag in listing],
    )
    return SimpleNamespace(house=house, analysis_status=status, analysis_run_id=run_id,
                           confirmed_facilities=confirmed, confirmation_snapshot=None)


def detection(key, run="run-1", status="done", items=None):
    return SimpleNamespace(
        run_id=run, storage_key=key, status=status, updated_at=None,
        detections=items if items is not None else [
            {"label": "refrigerator", "conf": .8}, {"label": "refrigerator", "conf": .9},
            {"label": "wardrobe", "conf": .7}, {"label": "bathtub", "conf": .3},
        ],
    )


def records(*keys, run="run-1", status="done", items=None):
    return [(detection(key, run, status, items), {"wardrobe": .6}) for key in keys]


def test_complete_run_requires_every_current_photo():
    row = landlord()
    keys = evidence.photo_keys(row)
    assert evidence.is_complete(records(PHOTOS[0]), keys) is False
    assert evidence.is_complete(records(*PHOTOS), keys) is True
    assert evidence.is_complete([], set()) is False  # 沒有照片不算完成。


def test_resolve_run_prefers_explicit_run_and_falls_back_to_unique_complete():
    row = landlord(run_id="explicit")
    runs = evidence.group_by_run(records(*PHOTOS, run="other"))
    assert evidence.resolve_run(row, runs) == "explicit"

    row = landlord(run_id=None)
    runs = evidence.group_by_run(records(*PHOTOS, run="only"))
    assert evidence.resolve_run(row, runs) == "only"

    runs["second"] = records(*PHOTOS, run="second")
    assert evidence.resolve_run(row, runs) is None  # 兩個完整批次無法唯一回推。


def test_snapshot_is_stable_and_tracks_evidence_changes():
    row = landlord()
    batch = records(*PHOTOS)
    baseline = evidence.equipment_evidence_snapshot(row, "run-1", batch)
    assert baseline == evidence.equipment_evidence_snapshot(row, "run-1", list(reversed(batch)))

    row.house.images[0].sort_order = 7  # 換封面不影響證據版本。
    assert evidence.equipment_evidence_snapshot(row, "run-1", batch) == baseline

    row.house.images.append(SimpleNamespace(storage_key="landlord/1/c.png", media_type="photo", sort_order=9))
    assert evidence.equipment_evidence_snapshot(row, "run-1", batch) != baseline


def test_review_status_unconfirmed_confirmed_and_stale():
    row = landlord(confirmed=[])
    batch = records(*PHOTOS)
    assert evidence.review_status(row, "run-1", batch) == "stale"

    row.confirmation_snapshot = evidence.equipment_evidence_snapshot(row, "run-1", batch)
    assert evidence.review_status(row, "run-1", batch) == "confirmed"

    row.confirmed_facilities = None
    assert evidence.review_status(row, "run-1", batch) == "unconfirmed"


def test_landlord_inference_uses_current_photo_positions_not_saved_sort_order():
    row = landlord()
    batch = records(*reversed(PHOTOS))
    batch[0][0].sort_order = 99
    result, summary, status = evidence.landlord_inference(row, batch)
    assert status == "unconfirmed"
    # 位置取自目前照片排序（a=1, b=2），不是辨識當時的 sort_order（99）。
    assert [entry["position"] for entry in result["冰箱"]] == [1, 2]
    assert [entry["position"] for entry in result["衣櫃"]] == [1, 2]
    assert result["冰箱"][0]["confidence"] == .9
    assert summary["model"] == "yolo26m" and summary["image_count"] == 2
    assert "浴缸" not in result  # 0.3 低於投影門檻。


@pytest.mark.parametrize("status,run_id,extra", [
    ("pending", "run-1", None),                                  # 分析尚未完成
    ("done", "run-1", None),                                     # 目前批次少一張
    ("done", None, records(*PHOTOS, run="other")
                  + records(*PHOTOS, run="third")),                # 舊房源有多個完整批次
])
def test_landlord_inference_withholds_incomplete_evidence(status, run_id, extra):
    row = landlord(status=status, run_id=run_id)
    batch = records(PHOTOS[0])  # 少一張照片
    if extra:
        batch += extra
    assert evidence.landlord_inference(row, batch) == ({}, None, "unconfirmed")


def test_is_inferred_reads_landlord_status_and_falls_back_for_591():
    listing = SimpleNamespace(landlord_record=SimpleNamespace(analysis_status="done"))
    assert evidence.is_inferred(listing) is True
    listing.landlord_record.analysis_status = "pending"
    assert evidence.is_inferred(listing, fallback=True) is False
    assert evidence.is_inferred(SimpleNamespace(), fallback=True) is True
