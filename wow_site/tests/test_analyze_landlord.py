from backend.services.landlord_environment_service import fingerprint
from scripts.analyze_landlord import pending_keys


def test_pending_when_photos_changed_or_parts_unfinished():
    keys = ["a", "b"]
    done = {"fingerprint": fingerprint(keys), "renovation": {"status": "done"}, "bathroom": {"status": "done"}}

    assert pending_keys(None, keys) is True
    assert pending_keys({**done, "fingerprint": fingerprint(["a"])}, keys) is True
    assert pending_keys({**done, "bathroom": {"status": "failed"}}, keys) is True
    assert pending_keys({**done, "renovation": {"status": "pending"}}, keys) is True
    assert pending_keys(done, keys) is False
    # 正在跑的不重複排隊。
    assert pending_keys({**done, "bathroom": {"status": "running"}}, keys) is False
