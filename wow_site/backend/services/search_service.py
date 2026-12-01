"""搜尋、個人化排名與放寬條件的建議。

三個入口：

- `search()`：一般搜尋。SQL 過濾後，依「地標距離 → 偏好分數 → 裝潢機率
  → 租金 → 刊登日期 → id」排序，再取當頁。沒有地標、裝潢與
  `updated_*` 條件時委派 `_paged_search()`，連偏好命中數都在 SQL 算，
  由 PostgreSQL 排序與分頁。
- `ranked()`：個人化排名。basic（0–40）＋ priority（0–60）都在 SQL 算好，
  由 PostgreSQL 排序與分頁；只有當頁 18 筆才水合完整資料列。
- `map_markers()`：地圖標記，固定雜湊抽樣取前 3,000 筆。
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from math import asin, ceil, cos, radians, sin, sqrt
import statistics
from types import SimpleNamespace

from backend.landlord.evidence import is_inferred
from backend.repositories.listing_repository import ListingRepository
from backend.repositories.place_repository import PlaceRepository
from backend.schemas.search import (
    ADJACENT,
    ALL_LABELS,
    MAX_RENT,
    QUANTITY_ADVANTAGE_RANGES,
    SearchPreferences,
    SearchRequest,
)
from backend.services import ranking_service as ranking
from backend.services import youbike_nearby
from backend.services.listing_service import ListingService, has_house_number

# shortcut: 標記上限 3,000 筆，超過就截斷並請使用者放大；若之後要完整覆蓋
# 大台北（約 11,800 筆），改成後端網格聚合再回傳。
MAP_MARKER_LIMIT = 3000

EARTH_RADIUS_M = 6_371_000
# 網格邊長取「搜尋半徑」對應的經緯度；1e-5 度約 1.1 公尺（台北的經度再乘 cos）。
# 邊長不小於半徑時，最近點一定落在自己或相鄰 8 格內。
NEAR_CELL_PER_METER = 1.1e-5


def distance_m(
    latitude1: float, longitude1: float, latitude2: float, longitude2: float
) -> float:
    """兩點直線距離（公尺）。"""
    delta_lat = radians(latitude2 - latitude1)
    delta_lon = radians(longitude2 - longitude1)
    a = (
        sin(delta_lat / 2) ** 2
        + cos(radians(latitude1))
        * cos(radians(latitude2))
        * sin(delta_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * asin(sqrt(a))


def nearest_places(
    listings, places, max_distance_m: int
) -> dict[int, tuple[float, str]]:
    """每筆房源到最近一個 POI 的距離；超過上限的不回傳。

    POI 先按網格分桶；591 常有大量房源共用同一個定位座標，因此同一座標
    只算一次。網格邊長跟著搜尋半徑放大，避免整座城市的密集類別拖慢查詢。
    """
    cell = max_distance_m * NEAR_CELL_PER_METER
    buckets: dict[tuple[int, int], list] = defaultdict(list)
    for place in places:
        buckets[
            (int(place.latitude // cell), int(place.longitude // cell))
        ].append(place)

    cache: dict[tuple[float, float], tuple[float, str] | None] = {}
    found: dict[int, tuple[float, str]] = {}
    for listing in listings:
        if listing.latitude is None or listing.longitude is None:
            continue
        key = (listing.latitude, listing.longitude)
        if key not in cache:
            cell_index = (
                int(listing.latitude // cell),
                int(listing.longitude // cell),
            )
            best: tuple[float, str] | None = None
            for delta_lat in (-1, 0, 1):
                for delta_lon in (-1, 0, 1):
                    for place in buckets.get(
                        (cell_index[0] + delta_lat, cell_index[1] + delta_lon), ()
                    ):
                        distance = distance_m(
                            listing.latitude,
                            listing.longitude,
                            place.latitude,
                            place.longitude,
                        )
                        if distance <= max_distance_m and (
                            best is None or distance < best[0]
                        ):
                            best = (distance, place.name)
            cache[key] = best
        best = cache[key]
        if best is not None:
            found[listing.id] = best
    return found


class SearchService:
    def __init__(
        self,
        repository: ListingRepository,
        listings: ListingService,
        places: PlaceRepository | None = None,
    ) -> None:
        self.repository = repository
        self.listings = listings
        self.places = places

    # ---- 搜尋 ----

    # 進來條件的處理位置（SearchRequest）：
    #
    #   SQL 過濾（ListingRepository._scope／_conditions，591 與房東房源共用）
    #     rent_min / rent_max        租金範圍；未指定時仍限制 3,000–500,000
    #     rental_types               kind IN (...)；獨立套房(2) 只留 suite 格局
    #     districts                  ml_listing_features.district
    #     area_min / area_max        ml_listing_features.area_ping
    #     bedrooms / living_rooms / bathrooms  只約束整層住家（kind=1）
    #     keywords                   title／描述 ILIKE（多個關鍵字是 AND）
    #     furniture.required         photo_detections EXISTS + listing_inference
    #     amenities.required         ml_listing_features 的布林旗標為 true
    #     renovation_tiers           listing_renovation EXISTS（見下方排序）
    #     bounds                     經緯度矩形
    #     updated_after/before       只查有可信 updated_at 的房東房源
    #
    #   Python 過濾（會改變 total）
    #     near_places / near_match / near_distance_m
    #        用 nearest_places() 算距離；all = 每個地標都在範圍內，
    #        any = 任一個在範圍內
    #
    #   Python 計分（只影響排序，不是硬性過濾）
    #     furniture.preferred        偵測到的家具 ÷ 偏好家具數
    #     amenities.preferred        591 設備旗標命中數（與家具合併計算）
    #     renovation_tiers           所選等級中最高的推估機率
    #
    #   分頁
    #     page / page_size
    #
    # 基底範圍（不論有沒有帶條件）：租金 3,000–500,000、來源仍在刊
    # （source_listings.is_active），再加上已發布且啟用的房東房源。

    def search(self, criterion: SearchRequest) -> dict:
        """一般搜尋：過濾 → 排序 → 取當頁 → 組卡片。

        排序鍵（由左到右，越小越前面）：

          1. 地標距離：near_match="all" 取最遠、其餘取最近；沒有地標時為 0
          2. -偏好分數：preferred_match() 的命中數 ÷ 偏好總數（0.0–1.0）
          3. -裝潢機率：所選 renovation_tiers 的最高機率；沒勾時為 0
          4. rent（None 視為 MAX_RENT）
          5. -upload_date.toordinal()（新到舊，None 視為最舊）
          6. id（平手時固定順序，讓分頁穩定）

        `sort_by="updated_at_desc"`、或帶 `updated_after`／`updated_before`
        時，改成依 `updated_at` 新到舊；此時候選只有房東房源（591 沒有可信
        的 updated_at）。

        沒有 `near_places` 與 `updated_*` 時走 `_paged_search()`，排序與分頁
        都由 PostgreSQL 完成（偏好命中數、裝潢機率也在那裡算）。有地標時走
        `_near_search()`：距離在 Python 算，但候選只搬輕量欄位、當頁才水合。
        只有 `updated_*` 時走 `_updated_search()`，候選就是房東房源。

        回傳 dict：
          items        Card 列表（只有當頁）
          total        符合條件的總筆數（不是當頁筆數）
          page         目前頁碼
          page_size    每頁筆數
          relaxations  total == 0 時的放寬建議；有地標查不到時為空
          另外在指定地標時附上 near_places／near_match／near_place
          （助手直接呼叫時使用）
        """
        if self._can_page_in_db(criterion):
            return self._paged_search(criterion)
        if criterion.near_places:
            return self._near_search(criterion)
        return self._updated_search(criterion)

    @staticmethod
    def _is_time_search(criterion: SearchRequest) -> bool:
        """依 `updated_at` 搜尋；591 沒有可信的 `updated_at`，只有房東房源。"""
        return (
            criterion.sort_by == "updated_at_desc"
            or criterion.updated_after is not None
            or criterion.updated_before is not None
        )

    def _updated_search(self, criterion: SearchRequest) -> dict:
        """依房東最後修改時間搜尋／排序。

        591 沒有可信的 `updated_at`，所以這條路徑只有房東房源（目前個位數），
        取完全部再切頁即可。排序鍵與原本 `sort_key()` 的 `updated_at` 分支
        相同：新到舊、同時間用 id 決勝。
        """
        landlord = self.repository.landlord_rows(criterion)
        ordered = sorted(
            landlord,
            key=lambda row: (self._updated_at_key(row[0].updated_at), row[0].id),
        )
        total = len(ordered)
        start = (criterion.page - 1) * criterion.page_size
        page_rows = [
            (listing, feature)
            for listing, feature in ordered[start : start + criterion.page_size]
        ]
        return {
            "items": self._page_items(criterion, page_rows, []),
            "total": total,
            "page": criterion.page,
            "page_size": criterion.page_size,
            "relaxations": self.relaxations(criterion) if total == 0 else [],
        }

    @staticmethod
    def _updated_at_key(updated_at) -> tuple:
        """`updated_at` 的新到舊排序鍵；None 視為最舊。"""
        if updated_at is None:
            updated_at = datetime.min.replace(tzinfo=timezone.utc)
        elif updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        updated_at = updated_at.astimezone(timezone.utc)
        return (
            -updated_at.toordinal(),
            -updated_at.hour,
            -updated_at.minute,
            -updated_at.second,
            -updated_at.microsecond,
        )

    def _page_items(
        self,
        criterion: SearchRequest,
        page_rows: list[tuple],
        near: list[dict],
    ) -> list[dict]:
        """當頁卡片：補齊交通、標籤、推論與裝潢，並附上地標距離。"""
        page_ids = [listing.id for listing, _ in page_rows]
        transit = self.repository.transit_map(page_ids)
        details = self.repository.counts(page_ids, ALL_LABELS)
        inferred = self.repository.inferred_ids(page_ids)
        renovation = self.repository.renovation_map(page_ids)

        items = []
        for listing, feature in page_rows:
            card = self.listings.card(
                listing,
                feature,
                details.get(listing.id, set()),
                criterion,
                transit.get(listing.id),
                renovation.get(listing.id),
            )
            card["inferred"] = is_inferred(listing, listing.id in inferred)
            if near:
                approximate = not has_house_number(listing.full_address)
                matches = [
                    {
                        "name": item["distances"][listing.id][1],
                        "distance_m": int(round(item["distances"][listing.id][0])),
                        "approximate": approximate,
                    }
                    for item in near
                    if listing.id in item["distances"]
                ]
                card["near_places"] = matches
                if matches:
                    # 舊欄位保留給既有前端；取最遠的地標，避免低估距離。
                    farthest = max(matches, key=lambda match: match["distance_m"])
                    card["near_place_name"] = farthest["name"]
                    card["near_place_distance_m"] = farthest["distance_m"]
                    card["near_place_approximate"] = farthest["approximate"]
            items.append(card)
        return items

    @staticmethod
    def _can_page_in_db(criterion: SearchRequest) -> bool:
        """排序鍵完全由資料庫欄位決定時，才把排序與分頁交給 PostgreSQL。

        只有兩種情況會留在 Python：

        - 有 `near_places`：距離要在 Python 算，而且會改變 total
        - `sort_by == "updated_at_desc"` 或帶 `updated_after`／`updated_before`

        偏好的命中率可以下推：分母對所有候選相同，`page_candidate_keys()`
        以命中數排序就等價。裝潢同理，選定等級的機率最大值就是原本的排序鍵。
        """
        if criterion.near_places:
            return False
        return not SearchService._is_time_search(criterion)

    @staticmethod
    def _sort_values(
        rent, upload_date, listing_id, hits: int = 0, renovation: float = 0.0
    ) -> tuple:
        """`_paged_search()` 的排序鍵。

        `hits` 是偏好命中數、`renovation` 是所選裝潢等級的機率；沒有的時候
        都是 0，排序就退回租金 → 上架日期 → id。
        """
        return (
            -hits,
            -renovation,
            rent or MAX_RENT,
            -((upload_date or date.min).toordinal()),
            listing_id,
        )

    def _paged_search(self, criterion: SearchRequest) -> dict:
        """排序鍵由資料庫欄位（含偏好命中數、裝潢機率）決定時的資料庫分頁版本。

        前置條件由 `_can_page_in_db()` 保證。流程：

        1. `page_candidate_keys()`：CTE + DISTINCT + `COUNT(*) OVER ()`，
           一次取得 591 候選的
           (id, rent, upload_date, 偏好命中數, 裝潢機率) 與總數。
        2. 合併房東房源（數量很少），用相同排序鍵
           `(-命中數, -裝潢機率, rent or 500000, -upload_date, id)` 切出當頁。
        3. `candidates_by_ids()`：只抓當頁 18 筆完整的 Listing／Feature。
        4. `total = 591 候選數 + 房東房源數 − 撞號數`。

        房東房源在 dict 後寫入，同 id 時覆蓋 591，與 `candidate_rows()`
        的行為一致。輸出結構與 `search()` 相同。
        """
        start = (criterion.page - 1) * criterion.page_size
        landlord = self.repository.landlord_rows(criterion)
        landlord_ids = [listing.id for listing, _ in landlord]
        # 多抓房東房源的數量，合併後才切得出正確的一頁；total 由同一次查詢回傳。
        keys, base_total = self.repository.page_candidate_keys(
            criterion, limit=start + criterion.page_size + len(landlord)
        )
        total = base_total
        if landlord_ids:
            total += len(landlord_ids) - self.repository.candidate_count(
                criterion, only_ids=landlord_ids
            )

        # 房東房源的偏好命中數與裝潢機率要自己算（591 那邊已經在 SQL 算好）。
        landlord_hits = self._landlord_preferred_hits(criterion, landlord)
        landlord_renovation = self._landlord_renovation(criterion, landlord)

        # 只用排序欄位合併；當頁才抓完整的 Listing／Feature。
        order: dict[int, tuple] = {
            listing_id: self._sort_values(
                rent, upload_date, listing_id, hits, renovation
            )
            for listing_id, rent, upload_date, hits, renovation in keys
        }
        for listing, _ in landlord:
            order[listing.id] = self._sort_values(
                listing.rent, listing.upload_date, listing.id,
                landlord_hits.get(listing.id, 0),
                landlord_renovation.get(listing.id, 0.0),
            )
        page_ids = [
            listing_id
            for listing_id, _ in sorted(order.items(), key=lambda pair: pair[1])[
                start : start + criterion.page_size
            ]
        ]

        landlord_by_id = {listing.id: (listing, feature) for listing, feature in landlord}
        fetched = {
            listing.id: (listing, feature)
            for listing, feature in self.repository.candidates_by_ids(page_ids)
        }
        page_rows = []
        for listing_id in page_ids:
            row = landlord_by_id.get(listing_id) or fetched.get(listing_id)
            if row is not None:
                page_rows.append(row)
        page_ids = [listing.id for listing, _ in page_rows]

        items = self._page_items(criterion, page_rows, [])

        return {
            "items": items,
            "total": total,
            "page": criterion.page,
            "page_size": criterion.page_size,
            "relaxations": self.relaxations(criterion) if total == 0 else [],
        }

    def _near_sources(self, criterion: SearchRequest) -> list[dict]:
        """每個地標關鍵字的 POI 清單（含錯誤狀態）。"""
        repository = self.places or PlaceRepository(self.repository.session)
        sources = []
        for keyword in criterion.near_places:
            error = None
            if youbike_nearby.is_youbike(keyword):
                try:
                    source = youbike_nearby.places()
                except RuntimeError:
                    source = []
                    error = "YouBike 資料暫時無法取得"
            else:
                source = repository.matching(keyword)
            sources.append(
                {"query": keyword, "source": source, "error": error}
            )
        return sources

    @staticmethod
    def _near_bbox(sources: list[dict], distance_m: int):
        """所有 POI 的聯集外框（外擴 `distance_m`）；沒有 POI 時回 None。

        這是精確距離過濾的**超集**：任何在 `distance_m` 內的房源一定落在
        框內，所以先用它在 SQL 縮小候選不會改變結果。
        """
        lats = []
        lons = []
        for item in sources:
            for place in item["source"]:
                lats.append(place.latitude)
                lons.append(place.longitude)
        if not lats:
            return None
        # 1 度緯度至少 110,574 公尺（赤道）；取 111,000 會略大於實際值，
        # 經度再除 cos(最高緯度)，確保框一定包住整個圓。
        delta_lat = distance_m / 111000.0
        lat_max = max(abs(lat) for lat in lats)
        cos_lat = max(cos(radians(lat_max)), 0.01)
        delta_lon = distance_m / (111000.0 * cos_lat)
        return (
            min(lats) - delta_lat,
            max(lats) + delta_lat,
            min(lons) - delta_lon,
            max(lons) + delta_lon,
        )

    @staticmethod
    def _near_distances(points: list, sources: list[dict], max_distance_m: int) -> list[dict]:
        """每個地標關鍵字到各候選的距離（只留 `max_distance_m` 以內的）。"""
        near: list[dict] = []
        for item in sources:
            source = item["source"]
            distances = (
                nearest_places(points, source, max_distance_m) if source else {}
            )
            near.append(
                {
                    "query": item["query"],
                    "available": bool(source),
                    "place_count": len(source),
                    "distances": distances,
                    "matched": len(distances),
                    "error": item["error"],
                }
            )
        return near

    def _near_search(self, criterion: SearchRequest) -> dict:
        """地標搜尋：距離在 Python 算，但只水合當頁。

        候選用 `candidate_key_rows()` 取純 tuple（id、座標、租金、上架日期、
        偏好命中數、裝潢機率），不建立 ORM 物件。距離一定得在 Python 算
        （與 `nearest_places()` 的網格演算法完全相同）；先用 POI 的聯集外框
        在 SQL 縮小候選，最後切出當頁才抓完整的資料列。
        """
        sources = self._near_sources(criterion)
        bbox = self._near_bbox(sources, criterion.near_distance_m)
        keys = (
            [] if self._is_time_search(criterion)
            else self.repository.candidate_key_rows(criterion, bbox=bbox)
        )
        landlord = self.repository.landlord_rows(criterion)
        # 房東房源只有個位數，和 591 候選一起算距離與排序。
        points = [
            SimpleNamespace(id=row[0], latitude=row[1], longitude=row[2])
            for row in keys
        ] + [listing for listing, _ in landlord]

        near = self._near_distances(
            points, sources, criterion.near_distance_m
        )
        available = all(item["available"] for item in near)

        def matched(listing_id: int) -> list[float]:
            return [
                item["distances"][listing_id][0]
                for item in near
                if listing_id in item["distances"]
            ]

        def proximity(listing_id: int) -> float:
            distances = matched(listing_id)
            if not distances:
                return 0.0
            return (
                max(distances)
                if criterion.near_match == "all"
                else min(distances)
            )

        candidate_ids = {row[0] for row in keys} | {
            listing.id for listing, _ in landlord
        }
        if criterion.near_match == "all":
            keep = {
                listing_id
                for listing_id in candidate_ids
                if len(matched(listing_id)) == len(near)
            }
        else:
            keep = {
                listing_id for listing_id in candidate_ids if matched(listing_id)
            }

        landlord_hits = self._landlord_preferred_hits(criterion, landlord)
        landlord_renovation = self._landlord_renovation(criterion, landlord)

        # 排序鍵與原本的 `sort_key()` 相同：距離 → 偏好命中 → 裝潢 → 租金
        # → 上架日期 → id。
        order: dict[int, tuple] = {}
        if self._is_time_search(criterion):
            # 依最後修改時間搜尋時，排序只看 `updated_at`（與原本的
            # `sort_key()` 相同）；591 沒有可信的 `updated_at`，`keys` 是空的。
            for listing, _ in landlord:
                if listing.id in keep:
                    order[listing.id] = (
                        self._updated_at_key(listing.updated_at),
                        listing.id,
                    )
        else:
            for listing_id, _lat, _lon, rent, upload_date, hits, renovation in keys:
                if listing_id in keep:
                    order[listing_id] = (
                        proximity(listing_id),
                        -int(hits),
                        -float(renovation),
                        rent or MAX_RENT,
                        -((upload_date or date.min).toordinal()),
                        listing_id,
                    )
            for listing, _ in landlord:
                if listing.id in keep:
                    order[listing.id] = (
                        proximity(listing.id),
                        -landlord_hits.get(listing.id, 0),
                        -landlord_renovation.get(listing.id, 0.0),
                        listing.rent or MAX_RENT,
                        -((listing.upload_date or date.min).toordinal()),
                        listing.id,
                    )

        total = len(order)
        start = (criterion.page - 1) * criterion.page_size
        page_ids = [
            listing_id
            for listing_id, _ in sorted(order.items(), key=lambda pair: pair[1])[
                start : start + criterion.page_size
            ]
        ]
        landlord_by_id = {
            listing.id: (listing, feature) for listing, feature in landlord
        }
        fetched = {
            listing.id: (listing, feature)
            for listing, feature in self.repository.candidates_by_ids(page_ids)
        }
        page_rows = []
        for listing_id in page_ids:
            row = landlord_by_id.get(listing_id) or fetched.get(listing_id)
            if row is not None:
                page_rows.append(row)

        items = self._page_items(criterion, page_rows, near)
        # 地點本身查不到時，放寬距離沒有意義，不要給誤導的建議。
        relaxations = (
            self.relaxations(criterion)
            if total == 0 and available
            else []
        )
        summaries = [
            {
                "query": item["query"],
                "available": item["available"],
                "place_count": item["place_count"],
                "matched": item["matched"],
                "max_distance_m": criterion.near_distance_m,
                "error": item["error"],
            }
            for item in near
        ]
        return {
            "items": items,
            "total": total,
            "page": criterion.page,
            "page_size": criterion.page_size,
            "relaxations": relaxations,
            "near_places": summaries,
            "near_match": criterion.near_match,
            # 舊欄位保留給既有呼叫端；error 只放在新的 near_places。
            "near_place": {
                key: value for key, value in summaries[0].items() if key != "error"
            },
        }

    def _landlord_preferred_hits(
        self, criterion: SearchRequest, landlord: list[tuple]
    ) -> dict[int, int]:
        """房東房源的偏好命中數，定義與 `preferred_match()` 相同。

        591 那側的命中數在 SQL 算好；房東房源只有個位數，留在 Python 補算。
        """
        furniture = [
            item.label for item in criterion.furniture if item.role == "preferred"
        ]
        amenities = [
            item.label for item in criterion.amenities if item.role == "preferred"
        ]
        if not landlord or not (furniture or amenities):
            return {}
        present = (
            self.repository.counts(
                [listing.id for listing, _ in landlord], tuple(furniture)
            )
            if furniture
            else {}
        )
        return {
            listing.id: len(
                self.listings.preferred_match(
                    criterion, present.get(listing.id, set()), feature
                )[0]
            )
            for listing, feature in landlord
        }

    def _landlord_renovation(
        self, criterion: SearchRequest, landlord: list[tuple]
    ) -> dict[int, float]:
        """房東房源在所選裝潢等級的機率；沒有分類資料時為 0。

        591 那側已在 SQL 用 `greatest(p_*)` 算好。房東房源目前沒有裝潢分類
        （`_conditions()` 勾裝潢時直接排除），這裡只是讓合併時排序鍵一致。
        """
        if not landlord or not criterion.renovation_tiers:
            return {}
        rows = self.repository.renovation_map(
            [listing.id for listing, _ in landlord]
        )
        return {
            listing_id: max(
                row.probability(tier) for tier in criterion.renovation_tiers
            )
            for listing_id, row in rows.items()
        }

    # ---- 地圖 ----

    def map_markers(self, criterion: SearchRequest) -> dict:
        """地圖標記：固定雜湊抽樣取前 3,000 筆，多抓一筆判斷是否截斷。"""
        rows, truncated = self.repository.map_rows(criterion, MAP_MARKER_LIMIT)
        return {
            "markers": [self.listings.marker(row) for row in rows],
            "truncated": truncated,
        }

    # ---- 個人化排名 ----

    def ranked(
        self, criterion: SearchRequest, preferences: SearchPreferences
    ) -> dict:
        """個人化排名：分數、排序與分頁全部交給 PostgreSQL。

        分數（0–100）：

          basic    = 40 × 已匹配權重 ÷ 已選權重
                     只計算 criterion 內 role="preferred" 且列在
                     BASIC_ITEM_WEIGHTS 的家具／設備；狀態見
                     basic_item_status()（matched／not_matched／unknown）。
          priority = 60 × Σ(權重 × 條件達成比例)
                     權重依勾選數量查 PRIORITY_WEIGHTS；條件未確認（unknown）
                     不計分，但會列入 rank["unknown"]。
          final    = clamp(basic + priority, 0, 100)

        排序鍵：
          -(basic.raw_score + priority.raw_score) → -priority.raw_score
          → rent → id

        `basic` 與 `priority` 都在 SQL 算好，只有當頁 18 筆才水合完整資料列；
        分數公式與 `ranking_service.rank_candidate()` 相同。中位數（相對優勢的
        比較基準）由 `candidate_medians()` 提供，同一組條件快取 60 秒。

        回傳 RankedSearchResponse：items（Card + rank）、total、page、
         page_size、relaxations、rank_meta（medians／advantage_ranges／
         unknown_total）。
        """
        return self._ranked_page_in_db(criterion, preferences)

    def _ranked_page_in_db(
        self, criterion: SearchRequest, preferences: SearchPreferences
    ) -> dict:
        """分數、排序與分頁全部交給 PostgreSQL。

        `basic`（0–40）與 `priority`（0–60）都在 SQL 算好，`ORDER BY`
        直接就是 `ranked()` 的排序鍵；只有當頁 18 筆才需要完整的 rank
        payload（evidence、items…）。分數公式與 `rank_candidate()` 相同。
        """
        start = (criterion.page - 1) * criterion.page_size
        landlord = self.repository.landlord_rows(criterion)
        landlord_ids = {listing.id for listing, _ in landlord}
        time_search = self._is_time_search(criterion)
        if time_search:
            # 591 沒有可信的 updated_at；候選只有房東房源。
            keys, base_total, unknown_total = [], 0, 0
            medians = ranking.candidate_medians(
                [(feature, None, None) for _, feature in landlord]
            )
        elif preferences.priorities:
            medians = self.repository.candidate_medians(criterion)
            keys, base_total, unknown_total = self.repository.rank_scored_page(
                criterion,
                preferences,
                medians,
                limit=start + criterion.page_size + len(landlord),
                # 房東房源在 Python 補算後合併，SQL 這邊先排除，避免撞號。
                exclude_ids=tuple(landlord_ids),
            )
        else:
            # 沒有生活優先時 `basic` 就是唯一的排序鍵；這條查詢比
            # `rank_scored_page()` 輕（不必算中位數的 window 與 priority）。
            page_keys, base_total = self.repository.rank_page_keys(
                criterion,
                limit=start + criterion.page_size + len(landlord),
                exclude_ids=tuple(landlord_ids),
            )
            keys = [
                (listing_id, rent, basic, 0.0)
                for listing_id, rent, basic in page_keys
            ]
            unknown_total = 0
            medians = self.repository.candidate_medians(criterion)
        total = base_total + len(landlord_ids)

        furniture_labels = tuple(
            dict.fromkeys(item.label for item in criterion.furniture)
        )
        landlord_present = (
            self.repository.counts(list(landlord_ids), furniture_labels)
            if landlord_ids and furniture_labels
            else {}
        )

        order: dict[int, tuple] = {
            listing_id: (-score, -priority, rent or MAX_RENT, listing_id)
            for listing_id, rent, score, priority in keys
        }
        landlord_by_id = {
            listing.id: (listing, feature) for listing, feature in landlord
        }
        for listing, feature in landlord:
            present = landlord_present.get(listing.id, set())
            score, priority, unknown = ranking.rank_sort_score(
                feature, present, False, criterion, preferences, medians, None
            )
            order[listing.id] = (
                -score,
                -priority,
                listing.rent or MAX_RENT,
                listing.id,
            )
            if unknown:
                unknown_total += 1

        page_ids = [
            listing_id
            for listing_id, _ in sorted(order.items(), key=lambda pair: pair[1])[
                start : start + criterion.page_size
            ]
        ]
        rank_rows = {
            row.listing_id: row
            for row in self.repository.rank_rows(criterion, listing_ids=page_ids)
        }
        fetched = {
            listing.id: (listing, feature)
            for listing, feature in self.repository.candidates_by_ids(page_ids)
        }
        details = self.repository.counts(page_ids, ALL_LABELS)
        renovation = self.repository.renovation_map(page_ids)

        items = []
        for listing_id in page_ids:
            landlord_row = landlord_by_id.get(listing_id)
            if landlord_row is not None:
                listing, feature = landlord_row
                feature_view = feature
                present = landlord_present.get(listing_id, set())
                inferred = False
                transit = None
            else:
                rank_row = rank_rows.get(listing_id)
                card_row = fetched.get(listing_id)
                if rank_row is None or card_row is None:
                    continue
                listing, feature = card_row
                feature_view = rank_row.feature
                present = set(rank_row.furniture)
                inferred = rank_row.inferred
                transit = self._rank_transit(rank_row)
            rank = ranking.rank_candidate(
                feature_view,
                present,
                inferred,
                criterion,
                preferences,
                medians,
                transit,
            )
            card = self.listings.card(
                listing,
                feature,
                details.get(listing.id, set()),
                criterion,
                transit,
                renovation.get(listing.id),
            )
            card["inferred"] = is_inferred(listing, inferred)
            card["rank"] = rank
            items.append(card)

        return {
            "items": items,
            "total": total,
            "page": criterion.page,
            "page_size": criterion.page_size,
            "relaxations": self.relaxations(criterion) if total == 0 else [],
            "rank_meta": {
                "enabled": True,
                "total": total,
                "candidate_total": total,
                "medians": medians,
                "advantage_ranges": QUANTITY_ADVANTAGE_RANGES,
                "unknown_total": unknown_total,
            },
        }

    @staticmethod
    def _rank_transit(row) -> dict | None:
        """`priority_condition()` 需要的捷運／公車欄位；沒有資料時 None。"""
        if not row.has_transit:
            return None
        return {
            "mrt_distance_m": row.mrt_distance_m,
            "mrt_station_name": row.mrt_station_name,
            "bus_distance_m": row.bus_distance_m,
            "bus_stop_name": row.bus_stop_name,
        }

    # ---- 放寬建議 ----

    def relaxations(self, criterion: SearchRequest) -> list[dict]:
        """`total == 0` 時產生放寬建議（不動原始查詢）。

        依序考慮：地標距離 ×2（上限 2,000 m）、租金上限 ×1.2、加入相鄰
        行政區、整層住家的房／廳／衛各減 1、把 required 家具／設備改為
        preferred、移除裝潢等級、移除關鍵字。回傳的 `criteria` 可直接再送
        一次搜尋。
        """
        steps: list[dict] = []
        # 放寬建議會存進 JSONB 對話 payload；日期時間必須先轉成 ISO 字串。
        base = criterion.model_dump(mode="json")
        base.pop("page", None)

        if criterion.near_places:
            relaxed_distance = min(2000, criterion.near_distance_m * 2)
            if relaxed_distance > criterion.near_distance_m:
                steps.append(
                    {
                        "kind": "place",
                        "description": f"距離放寬到 {relaxed_distance} 公尺",
                        "criteria": dict(
                            base,
                            near_distance_m=relaxed_distance,
                            near_places=list(criterion.near_places),
                        ),
                    }
                )

        if criterion.rent_max:
            relaxed = dict(
                base, rent_max=min(MAX_RENT, ceil(criterion.rent_max * 1.2))
            )
            steps.append(
                {
                    "kind": "rent",
                    "description": f"租金上限提高到 {relaxed['rent_max']} 元",
                    "criteria": relaxed,
                }
            )

        if criterion.districts:
            nearby = sorted(
                set(criterion.districts)
                | {
                    neighbor
                    for district in criterion.districts
                    for neighbor in ADJACENT.get(district, [])
                }
            )
            steps.append(
                {
                    "kind": "district",
                    "description": f"加入相鄰行政區：{'、'.join(nearby)}",
                    "criteria": dict(base, districts=nearby),
                }
            )

        if 1 in criterion.rental_types:
            reduced = {
                key: (value - 1 if value and value > 1 else value)
                for key in ("bedrooms", "living_rooms", "bathrooms")
                if (value := getattr(criterion, key)) is not None
            }
            if reduced and any(
                getattr(criterion, key) != value for key, value in reduced.items()
            ):
                steps.append(
                    {
                        "kind": "rooms",
                        "description": "房/廳/衛各減 1",
                        "criteria": dict(base, **reduced),
                    }
                )

        required_furniture = [
            item for item in criterion.furniture if item.role == "required"
        ]
        required_amenities = [
            item for item in criterion.amenities if item.role == "required"
        ]
        if required_furniture or required_amenities:
            relaxed_furniture = [
                {"label": item.label, "role": "preferred"}
                if item.role == "required"
                else item.model_dump()
                for item in criterion.furniture
            ]
            relaxed_amenities = [
                {"label": item.label, "role": "preferred"}
                if item.role == "required"
                else item.model_dump()
                for item in criterion.amenities
            ]
            target = (
                "家具與設備"
                if required_furniture and required_amenities
                else "家具" if required_furniture else "設備"
            )
            steps.append(
                {
                    "kind": "furniture",
                    "description": f"把必要{target}改為偏好",
                    "criteria": dict(
                        base,
                        furniture=relaxed_furniture,
                        amenities=relaxed_amenities,
                    ),
                }
            )

        if criterion.renovation_tiers:
            steps.append(
                {
                    "kind": "renovation",
                    "description": "移除裝潢等級限制",
                    "criteria": dict(base, renovation_tiers=[]),
                }
            )

        if criterion.keywords:
            steps.append(
                {
                    "kind": "keyword",
                    "description": f"移除關鍵字限制：{'、'.join(criterion.keywords)}",
                    "criteria": dict(base, keywords=[]),
                }
            )

        return steps

    # ---- 租金中位數 ----

    def rent_median(self, criterion: SearchRequest) -> dict:
        """租金中位數；樣本與口徑由 `repository.rent_median()` 決定。"""
        return self.repository.rent_median(criterion)

    def equipment_rent_stats(
        self, criterion: SearchRequest, equipment: str, amenity: str | None, *, use_yolo: bool = True
    ) -> dict:
        """依「有／沒有設備證據」分組，回傳中位數與 P25／P75。

        證據 = 591 設備旗標或影像偵測（`use_yolo=False` 時只看旗標）；
        分位數用 inclusive 對應線性插值。兩個分組都有樣本時，
        `median_difference` = 有證據的中位數 − 未確認的中位數。
        """
        groups: dict[bool, list[int]] = {True: [], False: []}
        for _, rent, has_evidence in self.repository.equipment_rent_values(criterion, equipment, amenity, use_yolo=use_yolo):
            groups[has_evidence].append(rent)
        items = []
        for has_evidence, label in [(True, "有設備證據"), (False, "未確認有設備")]:
            rents = groups[has_evidence]
            # inclusive 對應線性插值的 P25/P75；單筆樣本的分位數等於該筆租金。
            quartiles = statistics.quantiles(rents, n=4, method="inclusive") if len(rents) > 1 else rents * 3
            items.append({
                "equipment_status": label,
                "count": len(rents),
                "median": round(statistics.median(rents)) if rents else None,
                "p25": round(quartiles[0]) if rents else None,
                "p75": round(quartiles[2]) if rents else None,
            })
        return {
            "items": items,
            "median_difference": items[0]["median"] - items[1]["median"]
            if all(item["count"] for item in items) else None,
        }


__all__ = ["SearchService"]
