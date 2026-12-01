import pytest

from backend.services import youbike_service as service


def taipei_row(**changes):
    row = {
        "act": "1",
        "sno": "500101001",
        "sna": "YouBike2.0_捷運大安站",
        "latitude": 25.033,
        "longitude": 121.543,
        "available_rent_bikes": 3,
        "available_return_bikes": 5,
        "srcUpdateTime": "2026-11-03 09:30:52",
    }
    return {**row, **changes}


@pytest.fixture(autouse=True)
def reset_cache():
    service._cache = None
    yield
    service._cache = None


def test_normalize_taipei_filters_inactive_and_invalid_rows():
    rows = service.normalize_taipei(
        [
            taipei_row(),
            taipei_row(sno="2", act="0"),
            taipei_row(sno="3", latitude=None),
            taipei_row(sno="4", sna=""),
        ]
    )

    assert len(rows) == 1
    assert rows[0]["sno"] == "500101001"
    assert rows[0]["sna"] == "YouBike2.0_捷運大安站"
    assert rows[0]["srcUpdateTime"] == "2026-11-03T09:30:52+08:00"
    assert rows[0]["city"] == "Taipei"


def new_taipei_row(**changes):
    row = {
        "act": "1",
        "sno": "500201001",
        "sna": "YouBike2.0_下庄市場",
        "lat": "25.14678",
        "lng": "121.3999",
        "sbi_quantity": "5",
        "bemp": "14",
        "mday": "20261103T093402",
    }
    return {**row, **changes}


def test_normalize_new_taipei_maps_feed_and_filters_invalid_rows():
    rows = service.normalize_new_taipei(
        [
            new_taipei_row(),
            new_taipei_row(sno="2", act="0"),
            new_taipei_row(sno="3", lat=""),
            new_taipei_row(sno="4", sna=""),
        ]
    )

    assert len(rows) == 1
    assert rows[0]["sno"] == "500201001"
    assert rows[0]["sna"] == "YouBike2.0_下庄市場"
    assert rows[0]["latitude"] == 25.14678
    assert rows[0]["longitude"] == 121.3999
    assert rows[0]["available_rent_bikes"] == 5
    assert rows[0]["available_return_bikes"] == 14
    assert rows[0]["srcUpdateTime"] == "2026-11-03T09:34:02+08:00"
    assert rows[0]["city"] == "NewTaipei"


def test_get_stations_falls_back_when_one_source_fails(monkeypatch):
    monkeypatch.setattr(
        service, "_fetch_taipei", lambda: (_ for _ in ()).throw(RuntimeError("blob"))
    )
    monkeypatch.setattr(service, "_fetch_new_taipei", lambda: [{"city": "NewTaipei"}])

    assert service.get_stations() == [{"city": "NewTaipei"}]


def test_get_stations_raises_when_both_sources_fail(monkeypatch):
    monkeypatch.setattr(
        service, "_fetch_taipei", lambda: (_ for _ in ()).throw(RuntimeError("a"))
    )
    monkeypatch.setattr(
        service, "_fetch_new_taipei", lambda: (_ for _ in ()).throw(RuntimeError("b"))
    )

    with pytest.raises(RuntimeError):
        service.get_stations()


def test_get_stations_caches_for_a_minute(monkeypatch):
    calls = {"taipei": 0, "new_taipei": 0}

    def fetch_taipei():
        calls["taipei"] += 1
        return [{"city": "Taipei"}]

    def fetch_new_taipei():
        calls["new_taipei"] += 1
        return [{"city": "NewTaipei"}]

    monkeypatch.setattr(service, "_fetch_taipei", fetch_taipei)
    monkeypatch.setattr(service, "_fetch_new_taipei", fetch_new_taipei)

    assert len(service.get_stations()) == 2
    assert len(service.get_stations()) == 2
    assert calls == {"taipei": 1, "new_taipei": 1}
