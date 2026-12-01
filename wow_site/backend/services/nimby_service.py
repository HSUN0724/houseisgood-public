"""嫌惡設施查詢：房源周邊與行政區。

資料只有數百筆，直接讀進記憶體算距離；行政區沒有邊界幾何，因此以設施
地址中的行政區名稱比對，不是以行政區中心畫圓。
"""

from __future__ import annotations

from backend.repositories.listing_repository import ListingRepository
from backend.repositories.nimby_repository import NimbyRepository
from backend.schemas.nimby import (
    DEFAULT_NIMBY_RADIUS_M,
    NIMBY_CATEGORY_LABELS,
)
from backend.services.search_service import distance_m

MAX_LISTING_SITES = 10
MAX_DISTRICT_SITES = 20


def nearby_sites(
    sites,
    latitude: float,
    longitude: float,
    radius_m: int,
    categories: set[str] | None = None,
) -> list[tuple[float, object]]:
    """回傳半徑內的 (距離, 設施)，由近到遠。"""
    selected = categories or set(NIMBY_CATEGORY_LABELS)
    found = []
    for site in sites:
        if site.category not in selected:
            continue
        distance = distance_m(latitude, longitude, site.latitude, site.longitude)
        if distance <= radius_m:
            found.append((distance, site))
    found.sort(key=lambda item: (item[0], item[1].name))
    return found


def sites_in_districts(
    sites, districts: list[str], categories: set[str] | None = None
) -> list[object]:
    """地址包含指定行政區的設施，依類別、名稱排序。"""
    selected = categories or set(NIMBY_CATEGORY_LABELS)
    matched = [
        site
        for site in sites
        if site.category in selected
        and any(district in site.address for district in districts)
    ]
    return sorted(matched, key=lambda site: (site.category, site.name))


def category_counts(sites) -> dict[str, int]:
    counts: dict[str, int] = {}
    for site in sites:
        label = NIMBY_CATEGORY_LABELS.get(site.category, site.category)
        counts[label] = counts.get(label, 0) + 1
    return dict(sorted(counts.items()))


def site_payload(site, distance: float | None = None) -> dict:
    payload = {
        "name": site.name,
        "category": NIMBY_CATEGORY_LABELS.get(site.category, site.category),
        "subtype": site.subtype,
        "address": site.address,
    }
    if distance is not None:
        payload["distance_m"] = int(round(distance))
    return payload


class NimbyService:
    def __init__(
        self,
        repository: NimbyRepository,
        listings: ListingRepository,
    ) -> None:
        self.repository = repository
        self.listings = listings

    def query(
        self,
        *,
        listing_ids: list[int] | None = None,
        districts: list[str] | None = None,
        radius_m: int = DEFAULT_NIMBY_RADIUS_M,
        categories: list[str] | None = None,
    ) -> dict:
        sites = self.repository.all()
        selected = set(categories) if categories else None
        result: dict = {
            "categories": [
                NIMBY_CATEGORY_LABELS[key]
                for key in (categories or NIMBY_CATEGORY_LABELS)
            ],
            "listings": [],
            "districts": [],
            "note": (
                "資料來源：雙北開放資料。房源查詢是房源定位點到設施的直線距離，"
                "刊登地址只到路段時會有誤差；行政區查詢是依設施地址中的行政區比對，"
                "不是以行政區中心畫圓。total=0 只代表這份資料沒有查到，"
                "不代表實際附近一定沒有。"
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
            for listing_id in listing_ids:
                row = rows.get(listing_id)
                if row is None or row[0].latitude is None or row[0].longitude is None:
                    result["listings"].append(
                        {"id": listing_id, "available": False}
                    )
                    continue
                listing, feature = row
                found = nearby_sites(
                    sites,
                    listing.latitude,
                    listing.longitude,
                    radius_m,
                    selected,
                )
                result["listings"].append(
                    {
                        "id": listing.id,
                        "title": listing.title,
                        "district": feature.district,
                        "available": True,
                        "total": len(found),
                        "counts": category_counts(site for _, site in found),
                        "sites": [
                            site_payload(site, distance)
                            for distance, site in found[:MAX_LISTING_SITES]
                        ],
                    }
                )

        for district in districts or []:
            matched = sites_in_districts(sites, [district], selected)
            result["districts"].append(
                {
                    "district": district,
                    "total": len(matched),
                    "counts": category_counts(matched),
                    "sites": [
                        site_payload(site)
                        for site in matched[:MAX_DISTRICT_SITES]
                    ],
                }
            )

        return result
