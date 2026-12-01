import pytest

from scripts.load_nimby import rows_from_json


def site(**changes):
    base = {
        "id": "nimby-hospital-tpe-1",
        "category": "hospital",
        "name": "測試醫院",
        "subtype": "醫院",
        "address": "臺北市大安區測試路1號",
        "lat": 25.03,
        "lng": 121.54,
    }
    return {**base, **changes}


def test_rows_from_json_accepts_known_categories():
    rows = rows_from_json([site()])

    assert rows == [{
        "id": "nimby-hospital-tpe-1",
        "category": "hospital",
        "name": "測試醫院",
        "subtype": "醫院",
        "address": "臺北市大安區測試路1號",
        "latitude": 25.03,
        "longitude": 121.54,
    }]


def test_duplicate_id_or_unknown_category_is_rejected():
    with pytest.raises(SystemExit):
        rows_from_json([site(), site()])
    with pytest.raises(SystemExit):
        rows_from_json([site(category="unknown")])


def test_out_of_area_or_invalid_coordinates_are_rejected():
    with pytest.raises(SystemExit):
        rows_from_json([site(lat=22.6, lng=120.3)])
    with pytest.raises(SystemExit):
        rows_from_json([site(lat=None)])


def test_empty_payload_is_rejected():
    with pytest.raises(SystemExit):
        rows_from_json([])
