from types import SimpleNamespace

from backend.schemas.search import AMENITIES, SearchRequest, city_of
from backend.services.listing_service import ListingService
from backend.services.transit import mrt_bucket


def test_mrt_bucket_thresholds_match_the_crawler():
    assert mrt_bucket(None) == "no_mrt"
    assert mrt_bucket(299) == "<300"
    assert mrt_bucket(300) == "300-500"
    assert mrt_bucket(499) == "300-500"
    assert mrt_bucket(500) == "500-800"
    assert mrt_bucket(800) == "800+"


def test_city_of_covers_both_cities_and_rejects_others():
    assert city_of("大安區") == "台北市"
    assert city_of("板橋區") == "新北市"
    assert city_of("仁愛區") is None


def test_landlord_card_uses_house_distances_not_listing_transit():
    """房東房源用 wow.house.id，可能與 591 listing id 撞號。"""
    feature = SimpleNamespace(
        **{key: None for key in AMENITIES},
        district="板橋區", area_ping=20.0, bedrooms=1, living_rooms=0,
        bathrooms=1, current_floor_start=3, total_floor=5,
        nearest_mrt_distance_m=600, nearest_bus_distance_m=120,
    )
    listing = SimpleNamespace(
        id=7, title="房東房源", rent=20000, kind=2, images=[],
        source_url=None, fk_source_listing_id=None,
        landlord_record=SimpleNamespace(analysis_status="done"),
    )

    card = ListingService(None).card(
        listing, feature, set(), SearchRequest(),
        transit={"mrt_distance_m": 99, "bus_distance_m": 98},
    )

    assert card["mrt_distance_m"] == 600
    assert card["bus_distance_m"] == 120
