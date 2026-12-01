from fastapi.testclient import TestClient

from backend.main import app
from backend.services import youbike_service


def test_youbike_api_returns_stations_without_browser_cache(monkeypatch):
    monkeypatch.setattr(
        youbike_service,
        "get_stations",
        lambda: [
            {
                "sno": "500201001",
                "sna": "YouBike2.0_下庄市場",
                "latitude": 25.14678,
                "longitude": 121.3999,
                "available_rent_bikes": 5,
                "available_return_bikes": 14,
                "act": "1",
                "srcUpdateTime": "2026-11-03T09:34:02+08:00",
                "city": "NewTaipei",
            }
        ],
    )

    response = TestClient(app).get("/api/youbike")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == [
        {
            "sno": "500201001",
            "sna": "YouBike2.0_下庄市場",
            "latitude": 25.14678,
            "longitude": 121.3999,
            "available_rent_bikes": 5,
            "available_return_bikes": 14,
            "act": "1",
            "srcUpdateTime": "2026-11-03T09:34:02+08:00",
            "city": "NewTaipei",
        }
    ]


def test_youbike_api_returns_502_when_both_sources_fail(monkeypatch):
    def fail():
        raise RuntimeError("down")

    monkeypatch.setattr(youbike_service, "get_stations", fail)

    response = TestClient(app).get("/api/youbike")

    assert response.status_code == 502
