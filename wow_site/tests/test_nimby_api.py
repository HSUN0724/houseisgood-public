from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.deps import get_session
from backend.main import app


class FakeSession:
    def scalars(self, *args, **kwargs):
        return iter(
            [
                SimpleNamespace(
                    id="nimby-hospital-tpe-1", category="hospital", name="測試醫院",
                    subtype="醫院", address="臺北市大安區測試路1號",
                    latitude=25.03, longitude=121.54,
                ),
                SimpleNamespace(
                    id="nimby-gas_station-1", category="gas_station", name="測試加油站",
                    subtype="加油站", address="新北市板橋區測試路2號",
                    latitude=25.01, longitude=121.46,
                ),
            ]
        )


def override():
    yield FakeSession()


def test_nimby_api_returns_sites_and_cache_header():
    app.dependency_overrides[get_session] = override
    try:
        response = TestClient(app).get("/api/nimby")
    finally:
        app.dependency_overrides.pop(get_session, None)

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": "nimby-hospital-tpe-1", "category": "hospital", "name": "測試醫院",
            "subtype": "醫院", "address": "臺北市大安區測試路1號",
            "lat": 25.03, "lng": 121.54,
        },
        {
            "id": "nimby-gas_station-1", "category": "gas_station", "name": "測試加油站",
            "subtype": "加油站", "address": "新北市板橋區測試路2號",
            "lat": 25.01, "lng": 121.46,
        },
    ]
    assert response.headers["cache-control"] == "public, max-age=3600"
