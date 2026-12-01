from datetime import datetime, timedelta, timezone

from scripts.import_bus_stops import needs_refresh, rows_from_stops

NOW = datetime(2026, 11, 3, tzinfo=timezone.utc)


def test_rows_from_stops_maps_tdx_fields():
    rows = rows_from_stops([
        {
            "StopUID": "NWT10353",
            "StopID": "10353",
            "City": "NewTaipei",
            "StopName": {"Zh_tw": "板橋公車站", "En": "Banqiao Bus Station"},
            "StopPosition": {"PositionLat": 25.014, "PositionLon": 121.463},
            "StopAddress": "新北市板橋區文化路一段",
            "Bearing": "E",
            "StationID": "1001",
            "UpdateTime": "2026-10-28T09:36:19+08:00",
        }
    ])

    assert rows == [{
        "stop_uid": "NWT10353",
        "stop_id": "10353",
        "city": "NewTaipei",
        "name": "板橋公車站",
        "name_en": "Banqiao Bus Station",
        "address": "新北市板橋區文化路一段",
        "latitude": 25.014,
        "longitude": 121.463,
        "bearing": "E",
        "station_id": "1001",
        "source_updated_at": datetime.fromisoformat("2026-10-28T09:36:19+08:00"),
    }]


def test_rows_from_stops_skips_incomplete_records():
    rows = rows_from_stops([
        {"StopUID": "A", "StopName": {"Zh_tw": "無座標"}, "StopPosition": {}},
        {"StopUID": None, "StopName": {"Zh_tw": "缺 UID"}, "StopPosition": {"PositionLat": 1, "PositionLon": 2}},
        {"StopUID": "C", "StopName": {}, "StopPosition": {"PositionLat": 1, "PositionLon": 2}},
        {"StopUID": "D", "StopName": {"Zh_tw": "正常"}, "StopPosition": {"PositionLat": 1, "PositionLon": 2}},
    ])

    assert [row["stop_uid"] for row in rows] == ["D"]


def test_needs_refresh_only_after_a_week():
    assert needs_refresh(None, NOW) is True
    assert needs_refresh(NOW - timedelta(days=6), NOW) is False
    assert needs_refresh(NOW - timedelta(days=8), NOW) is True
