"""YouBike 站點轉成附近查詢 POI 的測試（不呼叫外部服務）。"""

from backend.services import youbike_nearby


def test_is_youbike_accepts_common_aliases() -> None:
    for keyword in (
        "YouBike",
        "youbike2.0",
        "Ubike",
        "U-Bike",
        "微笑單車",
        "公共自行車",
        "YouBike 站",
    ):
        assert youbike_nearby.is_youbike(keyword)

    assert not youbike_nearby.is_youbike("麥當勞")


def test_places_strips_prefix_and_skips_invalid_rows(monkeypatch) -> None:
    monkeypatch.setattr(
        youbike_nearby.youbike_service,
        "get_stations",
        lambda: [
            {
                "sno": "1",
                "sna": "YouBike2.0_捷運大安站",
                "latitude": 25.033,
                "longitude": 121.543,
            },
            {
                "sno": "2",
                "sna": "YouBike2.0E_市政府",
                "latitude": 25.041,
                "longitude": 121.565,
            },
            {"sno": "3", "sna": "", "latitude": 25.0, "longitude": 121.5},
            {"sno": "4", "sna": "壞站", "latitude": None, "longitude": 121.5},
        ],
    )

    places = youbike_nearby.places()

    assert [place.name for place in places] == ["捷運大安站", "市政府"]
    assert [place.id for place in places] == ["youbike-1", "youbike-2"]
    assert places[0].label == "YouBike"
    assert places[0].kind == "youbike"


def test_places_falls_back_to_coordinates_when_id_missing(monkeypatch) -> None:
    monkeypatch.setattr(
        youbike_nearby.youbike_service,
        "get_stations",
        lambda: [
            {"sna": "測試站", "latitude": 25.0, "longitude": 121.5},
        ],
    )

    assert youbike_nearby.places()[0].id == "youbike-25.0,121.5"
