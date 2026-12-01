"""Nominatim POI 的房源周邊與行政區查詢。

`wow.place` 沒有地址欄位，房源模式用直線距離；行政區模式用
`wow.district_boundary` 的 OSM 邊界判斷點位落在哪一區。
"""

from __future__ import annotations

from backend.repositories.listing_repository import ListingRepository
from backend.repositories.place_repository import PlaceRepository
from backend.schemas.nimby import DEFAULT_NIMBY_RADIUS_M
from backend.services import youbike_nearby
from backend.services.search_service import distance_m

MAX_PLACES_PER_QUERY = 5
MAX_DISTRICT_PLACES = 20


def nearby_places(
    places, latitude: float, longitude: float, radius_m: int
) -> list[tuple[float, object]]:
    """回傳半徑內的 (距離, POI)，由近到遠。"""
    found = []
    for place in places:
        distance = distance_m(latitude, longitude, place.latitude, place.longitude)
        if distance <= radius_m:
            found.append((distance, place))
    found.sort(key=lambda item: (item[0], item[1].name))
    return found


def place_payload(place, distance: float | None = None) -> dict:
    payload = {
        "name": place.name,
        "brand": place.brand or None,
        "label": place.label,
        "kind": place.kind,
    }
    if distance is not None:
        payload["distance_m"] = int(round(distance))
    return payload


class PlaceNearbyService:
    def __init__(
        self,
        repository: PlaceRepository,
        listings: ListingRepository,
    ) -> None:
        self.repository = repository
        self.listings = listings

    def query(
        self,
        *,
        listing_ids: list[int] | None = None,
        districts: list[str] | None = None,
        places: list[str],
        radius_m: int = DEFAULT_NIMBY_RADIUS_M,
    ) -> dict:
        places = list(dict.fromkeys(places))
        result: dict = {
            "queries": places,
            "listings": [],
            "districts": [],
            "note": (
                "資料來源：自架 Nominatim 的 OSM 圖資。房源模式是房源定位點到"
                "店家或地標的直線距離，刊登地址只到路段時會有誤差；"
                "行政區模式依 OSM 行政區邊界判定，邊界上的點可能歸到相鄰行政區。"
                "total=0 只代表這份資料沒有查到，不代表實際附近一定沒有。"
            ),
        }

        if listing_ids:
            result["radius_m"] = radius_m
            rows = {
                listing.id: (listing, feature)
                for listing, feature, _active in self.listings.rows_for(
                    list(listing_ids), include_delisted=True
                )
            }
            # 同一組關鍵字只查一次資料庫，讓多間房源共用結果。
            matches: dict[str, list] = {}
            errors: dict[str, str | None] = {}
            for keyword in places:
                if youbike_nearby.is_youbike(keyword):
                    try:
                        matches[keyword] = youbike_nearby.places()
                        errors[keyword] = None
                    except RuntimeError:
                        matches[keyword] = []
                        errors[keyword] = "YouBike 資料暫時無法取得"
                else:
                    matches[keyword] = self.repository.matching(keyword)
                    errors[keyword] = None
            for listing_id in listing_ids:
                row = rows.get(listing_id)
                if (
                    row is None
                    or row[0].latitude is None
                    or row[0].longitude is None
                ):
                    result["listings"].append(
                        {"id": listing_id, "available": False}
                    )
                    continue
                listing, feature = row
                seen: set[int] = set()
                items = []
                for keyword in places:
                    found = nearby_places(
                        matches[keyword],
                        listing.latitude,
                        listing.longitude,
                        radius_m,
                    )
                    # 同一個 POI 被多個關鍵字命中時，只放在第一個關鍵字底下。
                    unique = [
                        (distance, place)
                        for distance, place in found
                        if place.id not in seen
                    ]
                    seen.update(place.id for _, place in unique)
                    items.append(
                        {
                            "query": keyword,
                            "total": len(unique),
                            "places": [
                                place_payload(place, distance)
                                for distance, place in unique[:MAX_PLACES_PER_QUERY]
                            ],
                            "error": errors[keyword],
                        }
                    )
                result["listings"].append(
                    {
                        "id": listing.id,
                        "title": listing.title,
                        "district": feature.district,
                        "available": True,
                        "queries": items,
                    }
                )

        for district in districts or []:
            if not self.repository.district_exists(district):
                result["districts"].append(
                    {"district": district, "available": False, "queries": []}
                )
                continue
            seen: set[int] = set()
            items = []
            for keyword in places:
                error = None
                if youbike_nearby.is_youbike(keyword):
                    try:
                        stations = youbike_nearby.places()
                        ids = self.repository.ids_in_district(
                            [
                                (station.id, station.latitude, station.longitude)
                                for station in stations
                            ],
                            district,
                        )
                        matches = [
                            station for station in stations if station.id in ids
                        ]
                    except RuntimeError:
                        matches = []
                        error = "YouBike 資料暫時無法取得"
                else:
                    matches = self.repository.matching_in_district(
                        keyword, district
                    )
                matches = sorted(matches, key=lambda place: place.name)
                # 同一個 POI 被多個關鍵字命中時，只放在第一個關鍵字底下。
                unique = [place for place in matches if place.id not in seen]
                seen.update(place.id for place in unique)
                items.append(
                    {
                        "query": keyword,
                        "total": len(unique),
                        "places": [
                            place_payload(place)
                            for place in unique[:MAX_DISTRICT_PLACES]
                        ],
                        "error": error,
                    }
                )
            result["districts"].append(
                {"district": district, "available": True, "queries": items}
            )

        return result
