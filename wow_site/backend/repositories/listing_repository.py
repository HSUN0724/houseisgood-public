"""`lateterm` 房源與 `app` 推論資料的查詢。

只放 SQL；卡片組裝、評分與排序在 `backend/services/`。
591 查詢保留 `lateterm.listing` 為主體；公開房東候選另外讀取 `wow`，
只轉成相容的讀取欄位，不寫入來源表。租金統計仍沿用原本來源口徑。
"""

from __future__ import annotations

import statistics
import re
import threading
import time
from collections import OrderedDict, defaultdict, namedtuple
from collections.abc import Iterable
from datetime import date
from types import SimpleNamespace

from sqlalchemy import (
    Float,
    Text,
    and_,
    case,
    exists,
    false,
    func,
    literal,
    or_,
    select,
    true,
    type_coerce,
    union_all,
)
from sqlalchemy.orm import Session, defer, joinedload, selectinload

from backend.config.settings import settings
from backend.models.analytics import (
    ListingImageDetection,
    ListingInference,
    ListingTransit,
)
from backend.models.listing_bigram import ListingBigram
from backend.models.listing_detection import ListingDetection
from backend.models.photo_feature import ListingPhotoFeature
from backend.models.renovation import ListingRenovation
from backend.models.source import Feature, Listing, SourceListing
from backend.models.house import House, HouseFeature, HouseFacility, LandlordListing
from backend.persistence.storage.seaweedfs import SeaweedFSStorage
from backend.utils.like import like_pattern  # noqa: F401（既有呼叫端仍從這裡匯入）
from backend.schemas.search import (
    AMENITIES,
    AREA_PRIORITY_DEFAULT,
    AREA_PRIORITY_OPTIONS,
    BASIC_ITEM_WEIGHTS,
    DISTANCE_PRIORITY_DEFAULTS,
    FURNITURE,
    HIGH_FLOOR_DEFAULT,
    KIND_LABELS,
    MAX_AREA_PING,
    MAX_RENT,
    MIN_RENT,
    PRIORITY_WEIGHTS,
    QUANTITY_ADVANTAGE_RANGES,
    QUANTITY_PRIORITY_DEFAULTS,
    SPECIAL_FLOOR_TYPES,
    SearchRequest,
    district_values,
)


def photo_detections(
    *,
    columns: tuple[str, ...] = ("listing_id", "label", "position", "confidence"),
    labels: Iterable[str] | None = None,
    listing_ids: list[int] | None = None,
    min_confidence: float | None = None,
):
    """YOLO 家具偵測（`app`，唯讀同步）與本站照片特徵（`wow`）合併成同一份來源。

    兩表欄位相同；家具篩選、證據與排名只認 `FURNITURE` 內的標籤，因此新增照片
    特徵只要寫進 `wow.listing_photo_feature` 並登記到 `FURNITURE`。

    條件必須寫進 UNION ALL 的**兩個分支**：PostgreSQL 不會把外層的 `label`
    條件推進子查詢（實測會變成 Subquery Scan 的 Filter）。只選需要的欄位也讓
    索引能走 Index Only Scan，EXISTS 呼叫端則不必搬 `position`／`confidence`。
    """
    label_values = tuple(labels) if labels else None
    branches = []
    for model in (ListingImageDetection, ListingPhotoFeature):
        stmt = select(*(getattr(model, name) for name in columns))
        if label_values is not None:
            stmt = stmt.where(model.label.in_(label_values))
        if listing_ids is not None:
            stmt = stmt.where(model.listing_id.in_(listing_ids))
        if min_confidence is not None:
            stmt = stmt.where(model.confidence >= min_confidence)
        branches.append(stmt)
    return union_all(*branches).subquery("photo_detections")


def keyword_bigrams(keyword: str) -> list[str]:
    """關鍵字的相異 bigram（小寫、去重、排序）。

    與 `ILIKE` 一樣不分大小寫；兩個字以下無法產生 bigram（回空清單，
    呼叫端會退回原本的 `ILIKE`）。
    """
    text = keyword.strip().lower()
    return sorted({text[index : index + 2] for index in range(len(text) - 1)})


def listing_detections(
    *,
    columns: tuple[str, ...] = ("listing_id", "label"),
    labels: Iterable[str] | None = None,
    listing_ids: list[int] | None = None,
    min_confidence: float | None = None,
):
    """`wow.listing_detection` 的子查詢：每筆 listing 每個標籤一列。

    兩張照片層級表（`app.image_detections`、`wow.listing_photo_feature`）
    已由同步腳本合併去重，`confidence` 取最大值，所以這裡不需要 `DISTINCT`，
    也不必每次掃 48 萬列。
    """
    stmt = select(*(getattr(ListingDetection, name) for name in columns))
    if labels:
        stmt = stmt.where(ListingDetection.label.in_(tuple(labels)))
    if listing_ids is not None:
        stmt = stmt.where(ListingDetection.listing_id.in_(listing_ids))
    if min_confidence is not None:
        stmt = stmt.where(ListingDetection.confidence >= min_confidence)
    return stmt.subquery("listing_detections")


# 地圖標記只取需要的欄位；`Feature` 的設備旗標供預覽卡顯示。
MAP_COLUMNS = (    Listing.id,
    Listing.latitude,
    Listing.longitude,
    Listing.rent,
    Listing.kind,
    Listing.fk_source_listing_id,
    Listing.images,
    Listing.geocode_precision,
    Listing.geocode_source,
    Feature.district,
    Feature.area_ping,
    *[getattr(Feature, column) for column in AMENITIES],
)

# `ranked()` 評分只需要這些欄位；用 namedtuple 取代整包 ORM 物件，
# 兩萬多筆時差一個數量級（實測 971 ms → 291 ms）。
RANK_FEATURE_FIELDS = (
    "bedrooms",
    "bathrooms",
    "living_rooms",
    "area_ping",
    "floor_type",
    "floor_ratio",
    "current_floor_start",
    "total_floor",
    *AMENITIES,
)
RankFeature = namedtuple("RankFeature", RANK_FEATURE_FIELDS)
RankKey = namedtuple(
    "RankKey",
    (
        "listing_id",
        "rent",
        "feature",
        "has_transit",
        "mrt_distance_m",
        "mrt_station_name",
        "bus_distance_m",
        "bus_stop_name",
        "inferred",
        "furniture",
    ),
)


def _number(value: float):
    """強制 float8 常數。

    不指定型別時 PostgreSQL 會把混合型別提升成 `numeric`，算出來的
    `0.7 + 0.3` 會有 1e-16 的誤差，排序就會跟 Python 版本不一致。
    """
    return literal(value, type_=Float)


def _max_float(left, right):
    """兩個 float8 的最大值（`CASE` 版本的替代）。

    必須指定 `type_=Float`：SQLAlchemy 對 `greatest()` 的預設型別是
    NullType，後續除法會被提升成 `numeric`，`0.7 + 0.3` 就變成
    0.9999999999999999，排序會跟 Python 版本不一致（實測 high_floor
    7,255 筆差 1e-16）。
    """
    return func.greatest(left, right, type_=Float)


def _min_float(left, right):
    """兩個 float8 的最小值；型別理由同 `_max_float()`。"""
    return func.least(left, right, type_=Float)


def _clamp01(expression):
    """`ranking_service.clamp()` 的 SQL 版本（0–1）。"""
    return _min_float(_number(1.0), _max_float(_number(0.0), expression))


def _priority_ratio(cond, candidates, medians):
    """單一生活優先條件的 `(ratio, unknown)` SQL 表達式。

    逐項對應 `ranking_service.priority_condition()`：

    - 條件未確認（unknown）時 ratio 固定 0.5；
    - 特殊樓層（高／低樓層）ratio 0，但不算 unknown；
    - 其餘為 `0.7 × 是否達標 + 0.3 × 相對優勢`。

    `medians` 是 `candidate_medians()` 算好的值（Python float 或 None），
    直接當常數帶進 SQL，避免再開一個 CTE 讓候選被 materialize 兩次。
    """
    key = cond.key

    if key in ("elevator", "parking"):
        attr = "has_elevator" if key == "elevator" else "has_parking"
        marked = candidates.c[attr].is_(True)
        return case((marked, _number(1.0)), else_=_number(0.5)), ~marked

    if key in QUANTITY_PRIORITY_DEFAULTS:
        threshold = (
            cond.threshold
            if cond.threshold is not None
            else QUANTITY_PRIORITY_DEFAULTS[key]
        )
        value = candidates.c[key]
        median = medians.get(key)
        missing = value.is_(None)
        fit = case((value >= threshold, _number(1.0)), else_=_number(0.0))
        advantage = (
            _clamp01((value - _number(median)) / _number(QUANTITY_ADVANTAGE_RANGES[key]))
            if median is not None
            else _number(0.0)
        )
        return (
            case((missing, _number(0.5)), else_=_number(0.7) * fit + _number(0.3) * advantage),
            missing,
        )

    if key == "area":
        threshold = (
            cond.threshold
            if cond.threshold is not None
            else AREA_PRIORITY_DEFAULT
        )
        area = candidates.c.area_ping
        valid = and_(area > 0, area <= MAX_AREA_PING)
        index = AREA_PRIORITY_OPTIONS.index(threshold)
        if index == 0:
            fit = area <= AREA_PRIORITY_OPTIONS[1]
        elif index == len(AREA_PRIORITY_OPTIONS) - 1:
            fit = area > threshold
        else:
            fit = and_(
                area > threshold, area <= AREA_PRIORITY_OPTIONS[index + 1]
            )
        return (
            case(
                (valid, case((fit, _number(1.0)), else_=_number(0.0))),
                else_=_number(0.5),
            ),
            ~valid,
        )

    if key in DISTANCE_PRIORITY_DEFAULTS:
        threshold = (
            cond.threshold
            if cond.threshold is not None
            else DISTANCE_PRIORITY_DEFAULTS[key]
        )
        value = (
            candidates.c.mrt_distance_m
            if key == "mrt_500"
            else candidates.c.bus_distance_m
        )
        median = medians.get(key)
        missing = value.is_(None)
        fit = case((value <= threshold, _number(1.0)), else_=_number(0.0))
        advantage = (
            _clamp01(
                (_number(median) - value) / _max_float(_number(median), _number(1.0))
            )
            if median is not None
            else _number(0.0)
        )
        return (
            case((missing, _number(0.5)), else_=_number(0.7) * fit + _number(0.3) * advantage),
            missing,
        )

    floor_type = candidates.c.floor_type
    special = floor_type.in_(tuple(SPECIAL_FLOOR_TYPES))
    ratio_value = candidates.c.floor_ratio
    median = medians.get("floor_ratio")

    if key == "high_floor":
        threshold = (
            cond.threshold
            if cond.threshold is not None
            else HIGH_FLOOR_DEFAULT
        )
        current = candidates.c.current_floor_start
        unknown = or_(floor_type == "range", current.is_(None))
        fit = case((current >= threshold, _number(1.0)), else_=_number(0.0))
        middle = _number(1.0) - _number(median) if median is not None else None
        advantage = (
            case(
                (ratio_value.is_(None), _number(0.0)),
                else_=_clamp01(
                    (ratio_value - _number(median))
                    / _max_float(_number(1.0) - _number(median), _number(1e-9))
                ),
            )
            if median is not None
            else _number(0.0)
        )
        return (
            case(
                (special, _number(0.0)),
                (unknown, _number(0.5)),
                else_=_number(0.7) * fit + _number(0.3) * advantage,
            ),
            and_(~special, unknown),
        )

    # low_floor
    unknown = or_(floor_type == "range", ratio_value.is_(None))
    fit = case((ratio_value < _number(0.5), _number(1.0)), else_=_number(0.0))
    advantage = (
        _clamp01(
            (_number(median) - ratio_value) / _max_float(_number(median), _number(1e-9))
        )
        if median is not None
        else _number(0.0)
    )
    return (
        case(
            (special, _number(0.0)),
            (unknown, _number(0.5)),
            else_=_number(0.7) * fit + _number(0.3) * advantage,
        ),
        and_(~special, unknown),
    )


# `candidate_medians()` 是排名路徑的固定成本：23k 列 × 7 個
# `percentile_cont`，PROD 實測 69 ms，而 `/api/search/rank` 不論有沒有
# 生活優先都會算一次（rank_meta 要顯示）。中位數只隨資料變動，資料由同步
# 腳本更新，所以用短 TTL 的行程內快取即可；60 秒足以吸收翻頁與連續調整條件。
MEDIAN_CACHE_TTL_SECONDS = 60.0
MEDIAN_CACHE_MAX_ENTRIES = 256
_MEDIAN_CACHE: "OrderedDict[str, tuple[float, dict[str, float | None]]]" = OrderedDict()
_MEDIAN_CACHE_LOCK = threading.Lock()


def clear_median_cache() -> None:
    """清空候選中位數快取（測試與資料同步後使用）。"""
    with _MEDIAN_CACHE_LOCK:
        _MEDIAN_CACHE.clear()


def _median_cache_key(criterion: SearchRequest) -> str:
    """同一組篩選條件共用中位數；翻頁與排序不影響候選集合。"""
    return criterion.model_dump_json(exclude={"page", "page_size", "sort_by"})


class ListingRepository:
    """搜尋、明細與比較所需的查詢。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    # ---- 共用查詢片段 ----

    def _scope(self, stmt, active: bool = True):
        stmt = stmt.where(Listing.rent >= MIN_RENT, Listing.rent <= MAX_RENT)
        if active:
            # 已下架刊登只留在收藏與詳情頁，不進搜尋、排名、雷達與租金中位數。
            stmt = stmt.where(SourceListing.is_active.is_(True))
        return stmt

    def _join_features(self, stmt):
        # feature 的外鍵指向 source_listings.id，不是 listing.id。
        return stmt.join(
            SourceListing,
            SourceListing.source_listing_id == Listing.fk_source_listing_id,
        ).join(Feature, Feature.source_listing_fk == SourceListing.id)

    # ---- 影像推論 ----

    def counts(
        self, listing_ids: list[int] | None, labels: tuple[str, ...]
    ) -> dict[int, set[str]]:
        """各刊登偵測到的標籤；`listing_ids=None` 表示不限制（用於整批候選）。"""
        if not labels or listing_ids == []:
            return defaultdict(set)
        detections = listing_detections(
            columns=("listing_id", "label"),
            labels=labels,
            listing_ids=listing_ids,
            min_confidence=settings.detection_min_confidence,
        )
        stmt = select(detections.c.listing_id, detections.c.label)
        found: dict[int, set[str]] = defaultdict(set)
        for listing_id, label in self.session.execute(stmt):
            found[listing_id].add(label)
        for listing, _ in self.landlord_rows(listing_ids=listing_ids):
            found[listing.id] = {label for label in labels
                                 if FURNITURE.get(label) in listing.equipment_facilities}
        return found

    def furniture_evidence(
        self, listing_id: int
    ) -> tuple[set[str], dict[str, list[dict]]]:
        """回傳已偵測家具與每張照片的證據（與 `counts` 相同門檻）。"""
        detections = photo_detections(
            columns=("label", "position", "confidence"),
            labels=FURNITURE,
            listing_ids=[listing_id],
            min_confidence=settings.detection_min_confidence,
        )
        rows = self.session.execute(
            select(
                detections.c.label,
                detections.c.position,
                detections.c.confidence,
            )
            .order_by(detections.c.label, detections.c.position)
        ).all()
        present: set[str] = set()
        evidence: dict[str, list[dict]] = defaultdict(list)
        for label, position, confidence in rows:
            present.add(label)
            evidence[label].append(
                {"position": position, "confidence": round(float(confidence), 3)}
            )
        return present, dict(evidence)

    def inference_for(self, listing_id: int) -> ListingInference | None:
        return self.session.get(ListingInference, listing_id)

    def inferred_ids(self, listing_ids: list[int]) -> set[int]:
        if not listing_ids:
            return set()
        return set(
            self.session.scalars(
                select(ListingInference.listing_id).where(
                    ListingInference.listing_id.in_(listing_ids)
                )
            )
        )

    # ---- 裝潢等級 ----

    def renovation_map(self, listing_ids: list[int]) -> dict[int, ListingRenovation]:
        if not listing_ids:
            return {}
        return {
            row.listing_id: row
            for row in self.session.scalars(
                select(ListingRenovation).where(
                    ListingRenovation.listing_id.in_(listing_ids)
                )
            )
        }

    # ---- 交通 ----

    def transit_map(self, listing_ids: list[int] | None = None) -> dict[int, dict]:
        if listing_ids is not None and not listing_ids:
            return {}
        stmt = select(
            ListingTransit.listing_id,
            ListingTransit.mrt_station_key,
            ListingTransit.mrt_station_name,
            ListingTransit.mrt_distance_m,
            ListingTransit.bus_stop_uid,
            ListingTransit.bus_stop_name,
            ListingTransit.bus_distance_m,
        )
        if listing_ids is not None:
            stmt = stmt.where(ListingTransit.listing_id.in_(listing_ids))
        return {
            row.listing_id: {
                "mrt_station_key": row.mrt_station_key,
                "mrt_station_name": row.mrt_station_name,
                "mrt_distance_m": row.mrt_distance_m,
                "bus_stop_uid": row.bus_stop_uid,
                "bus_stop_name": row.bus_stop_name,
                "bus_distance_m": row.bus_distance_m,
            }
            for row in self.session.execute(stmt)
        }

    # ---- 房源 ----

    def _conditions(self, criterion: SearchRequest, listing=Listing, feature=Feature, *, landlord=False) -> list:
        """搜尋、排名與地圖共用的篩選條件（必填設備、偏好、格局都不放寬）。"""
        conditions = []
        if criterion.rental_types:
            conditions.append(listing.kind.in_(criterion.rental_types))
            if (
                set(criterion.rental_types) != set(KIND_LABELS)
                and 2 in criterion.rental_types
            ):
                # 獨立套房只留 suite 格局。
                conditions.append(
                    or_(listing.kind != 2, feature.layout_type == "suite")
                )
        if criterion.districts:
            conditions.append(
                feature.district.in_(district_values(criterion.districts))
            )
        if criterion.rent_min is not None:
            conditions.append(listing.rent >= criterion.rent_min)
        if criterion.rent_max is not None:
            conditions.append(listing.rent <= criterion.rent_max)
        if criterion.area_min is not None:
            conditions.append(feature.area_ping >= criterion.area_min)
        if criterion.area_max is not None:
            conditions.append(feature.area_ping <= criterion.area_max)
        for keyword in criterion.keywords:
            pattern = like_pattern(keyword)
            bigrams = keyword_bigrams(keyword)
            # 房東房源（`wow.house`）沒有 bigram 索引；1 字也無法用 bigram。
            if landlord or not bigrams:
                conditions.append(
                    or_(
                        listing.title.ilike(pattern, escape="\\"),
                        listing.description.ilike(pattern, escape="\\"),
                    )
                )
                continue
            conditions.append(
                Listing.id.in_(
                    select(ListingBigram.listing_id).where(
                        ListingBigram.bigrams.contains(bigrams)
                    )
                )
            )
            if len(keyword) > 2:
                # bigram 交集只是必要條件（超集），再用 ILIKE 驗證實際字串。
                conditions.append(
                    or_(
                        listing.title.ilike(pattern, escape="\\"),
                        listing.description.ilike(pattern, escape="\\"),
                    )
                )

        room_filters = []
        for column, value in (
            (feature.bedrooms, criterion.bedrooms),
            (feature.living_rooms, criterion.living_rooms),
            (feature.bathrooms, criterion.bathrooms),
        ):
            if value is not None:
                room_filters.append(column >= value)
        if room_filters:
            # 房／廳／衛 只約束整層住家。
            conditions.append(or_(listing.kind != 1, and_(*room_filters)))

        required = [
            item.label for item in criterion.furniture if item.role == "required"
        ]
        for label in required:
            if landlord:
                conditions.append(self._landlord_equipment(FURNITURE[label]))
                continue
            detections = listing_detections(
                columns=("listing_id",),
                labels=(label,),
                min_confidence=settings.detection_min_confidence,
            )
            conditions.append(
                exists().where(detections.c.listing_id == listing.id)
            )
        # 只跟 listing 有關、與 label 無關；放在迴圈外只加一次，否則每個
        # required 家具都會讓 planner 再掃一次 4 萬列。
        if required and not landlord:
            conditions.append(
                exists()
                .where(ListingInference.listing_id == listing.id)
                # `rank_rows()` 會 LEFT JOIN `listing_inference` 取 `inferred`；
                # 沒有這行的話子查詢會被自動關聯掉，編譯時直接報
                # "returned no FROM clauses"。
                .correlate_except(ListingInference)
            )

        for item in criterion.amenities:
            if item.role == "required":
                column = getattr(feature, item.label)
                conditions.append(self._landlord_equipment(AMENITIES[item.label], column)
                                  if landlord and item.label.startswith("has_") else column.is_(True))

        if criterion.renovation_tiers:
            if landlord:
                conditions.append(false())  # 尚無房東房源的裝潢分類。
            # 尚未推估的房源不出現在任何等級；不勾選時不受影響。
            # `correlate_except` 讓外層同時 join `listing_renovation` 時
            # （`page_candidate_keys()` 要取機率），子查詢仍保有自己的 FROM。
            conditions.append(
                exists()
                .where(
                    ListingRenovation.listing_id == listing.id,
                    ListingRenovation.tier.in_(criterion.renovation_tiers),
                )
                .correlate_except(ListingRenovation)
            )

        if criterion.bounds is not None:
            # 台北不跨 180 度經線，矩形比較與 ST_MakeEnvelope 等價，
            # 也不必更動 PostgreSQL 的 search_path。
            bounds = criterion.bounds
            conditions.append(listing.latitude.between(bounds.south, bounds.north))
            conditions.append(listing.longitude.between(bounds.west, bounds.east))

        return conditions

    def candidate_rows(
        self, criterion: SearchRequest
    ) -> list[tuple[Listing, Feature]]:
        time_search = (
            criterion.updated_after is not None
            or criterion.updated_before is not None
            or criterion.sort_by == "updated_at_desc"
        )
        rows = []
        if not time_search:
            # `description` 佔整張表 43 MB，但卡片、排名與排序都不用；延後載入
            # 讓候選（2 萬多筆）少搬一個大欄位，實測 1.1 s → 0.6 s。
            stmt = self._scope(self._join_features(select(Listing, Feature))).options(
                defer(Listing.description)
            )
            stmt = stmt.where(*self._conditions(criterion))
            rows = list(self.session.execute(stmt).all())
        rows += self.landlord_rows(criterion)
        # 先合併候選，既有 service 再統一排序與分頁；相同公開 ID 只出現一次。
        return list({listing.id: (listing, feature) for listing, feature in rows}.values())

    def _candidate_sorting(
        self,
        criterion: SearchRequest,
        *,
        extra_columns: tuple = (),
        bbox: tuple[float, float, float, float] | None = None,
    ):
        """候選的排序鍵查詢（未排序、未分頁）。

        回傳 `(candidates, by_id, hits, renovation)`：

        - `candidates`：CTE，含 `id`、`rent`、`upload_date`、`extra_columns`
          與偏好設備旗標／裝潢機率。
        - `by_id`：`candidates` 加上偏好命中數的 join，取 `hits` 時要用。
        - `hits`：偏好命中數的 SQL 表達式（沒有偏好時是常數 0）。
        - `renovation`：所選裝潢等級的機率最大值（沒勾時是常數 0）。

        偏好與裝潢的排序鍵都在這裡算好：分母對所有候選都相同，所以「命中數」
        與「命中率」排序等價；裝潢則是取所選等級的機率最大值。兩者原本都在
        Python 迴圈裡算，候選兩萬多筆時光水合就要一秒以上。
        """
        preferred_furniture = [
            item.label for item in criterion.furniture if item.role == "preferred"
        ]
        preferred_amenities = [
            item.label for item in criterion.amenities if item.role == "preferred"
        ]
        renovation_tiers = list(criterion.renovation_tiers)
        columns = [Listing.id, Listing.rent, Listing.upload_date, *extra_columns]
        # 設備旗標跟 feature 同表；`source_listings.source_listing_id` 沒有
        # UNIQUE 約束，但同一筆 listing 的 feature 一定相同，放進 DISTINCT
        # 不會產生額外的列。
        columns += [getattr(Feature, label) for label in preferred_amenities]
        if renovation_tiers:
            # 選定等級的機率取最大值，與原本 `row.probability(tier)` 的排序相同。
            columns.append(
                func.greatest(
                    *[
                        getattr(ListingRenovation, f"p_{tier}")
                        for tier in renovation_tiers
                    ]
                ).label("renovation")
            )
        stmt = self._join_features(select(*columns))
        if renovation_tiers:
            # `listing_renovation.listing_id` 是主鍵，一對一，不會放大列數。
            stmt = stmt.join(
                ListingRenovation, ListingRenovation.listing_id == Listing.id
            )
        conditions = list(self._conditions(criterion))
        if bbox is not None:
            # 地標搜尋的候選超集（見 `SearchService._near_bbox`）：精確距離
            # 仍在 Python 算，這裡只是先用外框減少搬運量。
            south, north, west, east = bbox
            conditions.append(Listing.latitude.between(south, north))
            conditions.append(Listing.longitude.between(west, east))
        candidates = (
            self._scope(stmt)
            .where(*conditions)
            .distinct()
            .cte("candidates")
        )

        hits = literal(0)
        by_id = candidates
        if preferred_furniture:
            # `listing_detection` 已是每筆 listing 每個標籤一列，直接計數。
            detections = listing_detections(
                columns=("listing_id", "label"),
                labels=tuple(preferred_furniture),
                min_confidence=settings.detection_min_confidence,
            )
            hits_cte = (
                select(
                    detections.c.listing_id, func.count().label("hits")
                )
                .group_by(detections.c.listing_id)
                .cte("preferred_hits")
            )
            hits = func.coalesce(hits_cte.c.hits, 0)
            by_id = by_id.outerjoin(
                hits_cte, hits_cte.c.listing_id == candidates.c.id
            )
        for label in preferred_amenities:
            hits = hits + case((candidates.c[label].is_(True), 1), else_=0)

        renovation = (
            candidates.c.renovation if renovation_tiers else literal(0.0)
        )
        return candidates, by_id, hits, renovation

    def page_candidate_keys(
        self, criterion: SearchRequest, *, limit: int
    ) -> tuple[list[tuple[int, int | None, date | None, int, float]], int]:
        """預設排序的前 `limit` 個 591 候選與總數。

        回傳 `(id, rent, upload_date, 偏好命中, 裝潢機率)`。

        只回傳排序所需的欄位，呼叫端切出當頁後才抓完整的 ORM 資料列。
        `source_listings`／`ml_listing_features` 的 join 可能會讓同一筆
        listing 出現多次，先用 `DISTINCT` 收斂；`COUNT(*) OVER ()` 在同一次
        掃描取得總數，避免為了 `total` 再跑一次完整條件。
        """
        candidates, by_id, hits, renovation = self._candidate_sorting(criterion)
        order = [
            candidates.c.rent.asc(),
            candidates.c.upload_date.desc().nullslast(),
            candidates.c.id.asc(),
        ]
        if criterion.renovation_tiers:
            order.insert(0, renovation.desc())
        if any(
            item.role == "preferred"
            for item in (*criterion.amenities, *criterion.furniture)
        ):
            order.insert(0, hits.desc())
        stmt = (
            select(
                candidates.c.id,
                candidates.c.rent,
                candidates.c.upload_date,
                hits.label("hits"),
                renovation.label("renovation"),
                func.count().over().label("total"),
            )
            .select_from(by_id)
            .order_by(*order)
            .limit(limit)
        )
        rows = self.session.execute(stmt).all()
        if not rows:
            return [], 0
        return (
            [(row[0], row[1], row[2], int(row[3]), float(row[4])) for row in rows],
            int(rows[0][5]),
        )

    def candidate_key_rows(
        self,
        criterion: SearchRequest,
        bbox: tuple[float, float, float, float] | None = None,
    ) -> list[tuple]:
        """全部 591 候選的排序鍵：`(id, lat, lon, rent, upload_date, 命中, 裝潢)`。

        給需要在 Python 端算排序鍵的呼叫端（目前只有地標距離）使用。回傳的是
        純 tuple，不水合 ORM：兩萬多筆時差一個數量級，而且只需要當頁時再
        用 `candidates_by_ids()` 取完整資料列。
        """
        candidates, by_id, hits, renovation = self._candidate_sorting(
            criterion,
            extra_columns=(Listing.latitude, Listing.longitude),
            bbox=bbox,
        )
        stmt = (
            select(
                candidates.c.id,
                candidates.c.latitude,
                candidates.c.longitude,
                candidates.c.rent,
                candidates.c.upload_date,
                hits.label("hits"),
                renovation.label("renovation"),
            )
            .select_from(by_id)
        )
        return list(self.session.execute(stmt).all())

    def rank_rows(
        self,
        criterion: SearchRequest,
        listing_ids: list[int] | None = None,
    ) -> list[RankKey]:
        """`ranked()` 評分所需的候選資料；不回傳 ORM 物件。

        一次查詢帶回評分要用的 feature 欄位、捷運／公車距離與是否已推論，
        取代原本「水合兩萬多個 ORM 物件 + 兩支兩萬多參數的 IN 查詢」。
        `listing_transit`／`listing_inference` 的 `listing_id` 都是主鍵，
        用 LEFT JOIN 不會放大列數。

        `listing_ids` 有值時只抓這幾筆（給「已在 SQL 排序、只需當頁」的
        呼叫端）。
        """
        if listing_ids is not None and not listing_ids:
            return []
        if (
            criterion.updated_after is not None
            or criterion.updated_before is not None
            or criterion.sort_by == "updated_at_desc"
        ):
            # 591 沒有可信的 updated_at；與 `candidate_rows()` 一致。
            return []
        columns = [Listing.id, Listing.rent]
        columns += [getattr(Feature, name) for name in RANK_FEATURE_FIELDS]
        columns += [
            ListingTransit.listing_id.is_not(None).label("has_transit"),
            ListingTransit.mrt_distance_m,
            ListingTransit.mrt_station_name,
            ListingTransit.bus_distance_m,
            ListingTransit.bus_stop_name,
            ListingInference.listing_id.is_not(None).label("inferred"),
        ]
        # 使用者勾選的家具是否被偵測到（`basic` 分數要用）。原本是另一支
        # `counts(None, ...)` 查詢，這裡用 EXISTS 併進同一趟掃描。
        furniture_labels = tuple(
            dict.fromkeys(item.label for item in criterion.furniture)
        )
        for index, label in enumerate(furniture_labels):
            detections = listing_detections(
                columns=("listing_id",),
                labels=(label,),
                min_confidence=settings.detection_min_confidence,
            )
            columns.append(
                exists().where(detections.c.listing_id == Listing.id).label(
                    f"furniture_{index}"
                )
            )
        stmt = (
            self._scope(self._join_features(select(*columns)))
            .outerjoin(ListingTransit, ListingTransit.listing_id == Listing.id)
            .outerjoin(ListingInference, ListingInference.listing_id == Listing.id)
            .where(*self._conditions(criterion))
            .distinct()
        )
        if listing_ids is not None:
            stmt = stmt.where(Listing.id.in_(listing_ids))
        size = len(RANK_FEATURE_FIELDS)
        base = 2 + size
        furniture_end = base + 6
        return [
            RankKey(
                row[0],
                row[1],
                RankFeature(*row[2 : 2 + size]),
                bool(row[base]),
                row[base + 1],
                row[base + 2],
                row[base + 3],
                row[base + 4],
                bool(row[base + 5]),
                frozenset(
                    label
                    for label, present in zip(
                        furniture_labels, row[furniture_end:]
                    )
                    if present
                ),
            )
            for row in self.session.execute(stmt).all()
        ]

    @staticmethod
    def _median_of(column):
        # `percentile_cont` 回傳 double precision；用 type_coerce 告訴
        # SQLAlchemy 型別，否則後續運算會被提升成 numeric（產生 1e-16 誤差）。
        return type_coerce(
            func.percentile_cont(0.5).within_group(column.asc()), Float
        )

    def candidate_medians(self, criterion: SearchRequest) -> dict[str, float | None]:
        """本次候選的中位數（591 房源），作為「相對優勢」的比較基準。

        用 `percentile_cont` 直接在資料庫算，不必把兩萬多筆的欄位搬回 Python
        再跑 `statistics.median`。無效值（坪數範圍、特殊樓層）以 NULL 排除。

        同一組篩選條件的結果快取 `MEDIAN_CACHE_TTL_SECONDS` 秒：這條查詢是
        排名路徑最大的一筆固定成本，而中位數只隨資料同步變動。
        """
        cache_key = _median_cache_key(criterion)
        now = time.monotonic()
        with _MEDIAN_CACHE_LOCK:
            cached = _MEDIAN_CACHE.get(cache_key)
            if cached is not None and cached[0] > now:
                _MEDIAN_CACHE.move_to_end(cache_key)
                return dict(cached[1])

        candidates = (
            self._scope(
                self._join_features(
                    select(
                        Listing.id,
                        Feature.bedrooms,
                        Feature.bathrooms,
                        Feature.living_rooms,
                        Feature.area_ping,
                        Feature.floor_type,
                        Feature.floor_ratio,
                        ListingTransit.mrt_distance_m,
                        ListingTransit.bus_distance_m,
                    ).select_from(Listing)
                )
            )
            .outerjoin(ListingTransit, ListingTransit.listing_id == Listing.id)
            .where(*self._conditions(criterion))
            .distinct()
            .cte("median_candidates")
        )
        area = case(
            (
                and_(
                    candidates.c.area_ping > 0,
                    candidates.c.area_ping <= MAX_AREA_PING,
                ),
                candidates.c.area_ping,
            ),
            else_=None,
        )
        floor = case(
            (
                and_(
                    candidates.c.floor_type.notin_(tuple(SPECIAL_FLOOR_TYPES)),
                    candidates.c.floor_type != "range",
                    candidates.c.floor_ratio.is_not(None),
                ),
                _min_float(
                    _number(1.0), _max_float(_number(0.0), candidates.c.floor_ratio)
                ),
            ),
            else_=None,
        )
        fields = {
            "bedrooms": candidates.c.bedrooms,
            "bathrooms": candidates.c.bathrooms,
            "living_rooms": candidates.c.living_rooms,
            "area": area,
            "mrt_500": candidates.c.mrt_distance_m,
            "bus_500": candidates.c.bus_distance_m,
            "floor_ratio": floor,
        }
        row = self.session.execute(
            select(*[self._median_of(column) for column in fields.values()])
        ).one()
        medians = {
            name: (None if value is None else float(value))
            for name, value in zip(fields, row)
        }
        with _MEDIAN_CACHE_LOCK:
            _MEDIAN_CACHE[cache_key] = (
                time.monotonic() + MEDIAN_CACHE_TTL_SECONDS,
                dict(medians),
            )
            _MEDIAN_CACHE.move_to_end(cache_key)
            while len(_MEDIAN_CACHE) > MEDIAN_CACHE_MAX_ENTRIES:
                _MEDIAN_CACHE.popitem(last=False)
        return medians

    def _rank_candidates_cte(self, criterion: SearchRequest, priorities=()):
        """評分用的候選 CTE（不水合 ORM 物件）。

        只選評分實際會用到的欄位：`DISTINCT` 的列越窄，掃描與排序越快
        （原本固定帶 25 個 feature 欄位）。

        回傳 `(candidates, selected, furniture_labels)`：

        - `selected`：`basic` 分數計入的偏好項目（`BASIC_ITEM_WEIGHTS`）。
        - `furniture_labels`：其中屬於家具的標籤（用 EXISTS 帶回命中）。
        """
        selected = []
        seen = set()
        for item in [*criterion.amenities, *criterion.furniture]:
            if item.role != "preferred":
                continue
            if item.label in BASIC_ITEM_WEIGHTS and item.label not in seen:
                seen.add(item.label)
                selected.append(item)
        furniture_labels = tuple(
            item.label for item in selected if item.label not in AMENITIES
        )
        priority_keys = {cond.key for cond in priorities}
        amenity_labels = {item.label for item in selected if item.label in AMENITIES}
        if "elevator" in priority_keys:
            amenity_labels.add("has_elevator")
        if "parking" in priority_keys:
            amenity_labels.add("has_parking")

        columns = [Listing.id, Listing.rent]
        columns += [
            getattr(Feature, name)
            for name in (
                "bedrooms",
                "bathrooms",
                "living_rooms",
                "area_ping",
                "floor_type",
                "floor_ratio",
                "current_floor_start",
            )
        ]
        columns += [getattr(Feature, name) for name in sorted(amenity_labels)]
        needs_inference = bool(furniture_labels)
        needs_transit = bool(priority_keys & {"mrt_500", "bus_500"})
        if needs_inference:
            columns.append(
                ListingInference.listing_id.is_not(None).label("inferred")
            )
        if needs_transit:
            columns += [
                ListingTransit.mrt_distance_m,
                ListingTransit.bus_distance_m,
            ]
        for index, label in enumerate(furniture_labels):
            detections = listing_detections(
                columns=("listing_id",),
                labels=(label,),
                min_confidence=settings.detection_min_confidence,
            )
            columns.append(
                exists().where(detections.c.listing_id == Listing.id).label(
                    f"furniture_{index}"
                )
            )
        stmt = self._scope(
            self._join_features(select(*columns).select_from(Listing))
        )
        if needs_transit:
            stmt = stmt.outerjoin(
                ListingTransit, ListingTransit.listing_id == Listing.id
            )
        if needs_inference:
            stmt = stmt.outerjoin(
                ListingInference, ListingInference.listing_id == Listing.id
            )
        candidates = (
            stmt.where(*self._conditions(criterion))
            .distinct()
            .cte("rank_candidates")
        )
        return candidates, selected, furniture_labels

    @staticmethod
    def _basic_score(candidates, selected, furniture_labels):
        """`basic`（0–40）：偏好家具／設備的加權達成率。"""
        selected_weight = sum(BASIC_ITEM_WEIGHTS[item.label] for item in selected)
        if not selected_weight:
            return _number(0.0)
        matched = _number(0.0)
        for item in selected:
            label = item.label
            weight = BASIC_ITEM_WEIGHTS[label]
            if label in AMENITIES:
                matched = matched + case(
                    (candidates.c[label].is_(True), _number(weight)),
                    else_=_number(0.0),
                )
            else:
                index = furniture_labels.index(label)
                matched = matched + case(
                    (
                        and_(
                            candidates.c[f"furniture_{index}"],
                            candidates.c.inferred,
                        ),
                        _number(weight),
                    ),
                    else_=_number(0.0),
                )
        return _number(40.0) * matched / _number(selected_weight)

    def rank_scored_page(
        self,
        criterion: SearchRequest,
        preferences,
        medians: dict,
        *,
        limit: int,
        exclude_ids: tuple[int, ...] = (),
    ) -> tuple[list[tuple[int, int | None, float, float]], int]:
        """生活優先的評分、排序與分頁全部在 SQL 完成。

        回傳 `(當頁 [(id, rent, 分數, priority)], 總數, unknown_total, 中位數)`。
        分數公式與 `ranking_service.rank_candidate()` 相同；`exclude_ids`
        用來排除房東房源（呼叫端自行用 Python 補算後合併）。
        """
        candidates, selected, furniture_labels = self._rank_candidates_cte(
            criterion, preferences.priorities
        )

        basic = self._basic_score(candidates, selected, furniture_labels)
        weights = PRIORITY_WEIGHTS[len(preferences.priorities)]
        priority = _number(0.0)
        unknown_flags = []
        for index, cond in enumerate(preferences.priorities):
            ratio, unknown = _priority_ratio(cond, candidates, medians)
            priority = priority + _number(60.0 * weights[index]) * ratio
            unknown_flags.append(unknown)
        priority = _min_float(
            _number(60.0), _max_float(_number(0.0), priority)
        )
        score = basic + priority
        unknown_count = (
            case((or_(*unknown_flags), 1), else_=0)
            if unknown_flags
            else literal(0)
        )

        stmt = select(
            candidates.c.id,
            candidates.c.rent,
            score.label("score"),
            priority.label("priority"),
            func.count().over().label("total"),
            func.sum(unknown_count).over().label("unknown_total"),
        )
        if exclude_ids:
            stmt = stmt.where(candidates.c.id.notin_(list(exclude_ids)))
        stmt = stmt.order_by(
            score.desc(),
            priority.desc(),
            candidates.c.rent.asc(),
            candidates.c.id.asc(),
        ).limit(limit)
        rows = self.session.execute(stmt).all()
        if not rows:
            return [], 0, 0
        return (
            [(row[0], row[1], float(row[2]), float(row[3])) for row in rows],
            int(rows[0][4]),
            int(rows[0][5] or 0),
        )

    def rank_page_keys(
        self,
        criterion: SearchRequest,
        *,
        limit: int,
        exclude_ids: tuple[int, ...] = (),
    ) -> tuple[list[tuple[int, int | None, float]], int]:
        """沒有生活優先條件時的前 `limit` 個候選 `(id, rent, basic)` 與總數。

        `basic`（0–40）是偏好家具／設備的加權達成率（`BASIC_ITEM_WEIGHTS`）。
        沒有 `preferences.priorities` 時它就是唯一的排序鍵，所以排序與分頁
        都可以留在資料庫，不必把兩萬多筆搬回 Python 算分。
        """
        selected = []
        seen = set()
        for item in [*criterion.amenities, *criterion.furniture]:
            if item.role != "preferred":
                continue
            if item.label in BASIC_ITEM_WEIGHTS and item.label not in seen:
                seen.add(item.label)
                selected.append(item)
        selected_weight = sum(BASIC_ITEM_WEIGHTS[item.label] for item in selected)
        amenity_labels = [item.label for item in selected if item.label in AMENITIES]
        furniture_labels = [item.label for item in selected if item.label not in AMENITIES]

        columns = [Listing.id, Listing.rent]
        columns += [getattr(Feature, label) for label in amenity_labels]
        present_columns = []
        for index, label in enumerate(furniture_labels):
            detections = listing_detections(
                columns=("listing_id",),
                labels=(label,),
                min_confidence=settings.detection_min_confidence,
            )
            present_columns.append(
                exists().where(detections.c.listing_id == Listing.id).label(
                    f"furniture_{index}"
                )
            )
        columns += present_columns
        if furniture_labels:
            # 家具的 matched 需要「已推論」；未推論一律算 unknown（不計分子）。
            columns.append(
                ListingInference.listing_id.is_not(None).label("inferred")
            )

        stmt = self._scope(
            self._join_features(select(*columns).select_from(Listing))
        )
        if furniture_labels:
            stmt = stmt.outerjoin(
                ListingInference, ListingInference.listing_id == Listing.id
            )
        candidates = (
            stmt.where(*self._conditions(criterion))
            .distinct()
            .cte("rank_candidates")
        )

        if selected_weight:
            matched = _number(0.0)
            for label in amenity_labels:
                matched = matched + case(
                    (candidates.c[label].is_(True), BASIC_ITEM_WEIGHTS[label]),
                    else_=_number(0.0),
                )
            for index, label in enumerate(furniture_labels):
                matched = matched + case(
                    (
                        and_(
                            candidates.c[f"furniture_{index}"],
                            candidates.c.inferred,
                        ),
                        BASIC_ITEM_WEIGHTS[label],
                    ),
                    else_=_number(0.0),
                )
            basic = _number(40.0) * matched / _number(selected_weight)
        else:
            basic = _number(0.0)

        stmt = (
            select(
                candidates.c.id,
                candidates.c.rent,
                basic.label("basic"),
                func.count().over().label("total"),
            )
            .order_by(
                basic.desc(), candidates.c.rent.asc(), candidates.c.id.asc()
            )
            .limit(limit)
        )
        if exclude_ids:
            stmt = stmt.where(candidates.c.id.notin_(list(exclude_ids)))
        rows = self.session.execute(stmt).all()
        if not rows:
            return [], 0
        return (
            [(row[0], row[1], float(row[2])) for row in rows],
            int(rows[0][3]),
        )

    def candidates_by_ids(
        self, listing_ids: list[int]
    ) -> list[tuple[Listing, Feature]]:
        """依指定 id 取回 `(Listing, Feature)`；只給當頁使用。"""
        if not listing_ids:
            return []
        stmt = self._join_features(select(Listing, Feature)).where(
            Listing.id.in_(listing_ids)
        )
        by_id: dict[int, tuple[Listing, Feature]] = {}
        for listing, feature in self.session.execute(stmt):
            by_id.setdefault(listing.id, (listing, feature))
        return [by_id[listing_id] for listing_id in listing_ids if listing_id in by_id]

    def candidate_count(
        self, criterion: SearchRequest, *, only_ids: list[int] | None = None
    ) -> int:
        """符合條件的 591 筆數；`only_ids` 用來算與房東房源撞號的重複數。"""
        if only_ids is not None and not only_ids:
            return 0
        stmt = self._scope(
            self._join_features(select(func.count(func.distinct(Listing.id))))
        ).where(*self._conditions(criterion))
        if only_ids is not None:
            stmt = stmt.where(Listing.id.in_(only_ids))
        return int(self.session.execute(stmt).scalar_one())

    @staticmethod
    def _landlord_equipment(tag, column=None):
        confirmed = LandlordListing.confirmed_facilities
        # JSONB 的 JSON null 與 SQL NULL 讀回都是 None，兩者皆為未確認。
        unconfirmed = or_(confirmed.is_(None), func.jsonb_typeof(confirmed) == "null")
        confirmed_has = confirmed.contains([tag])
        if tag == "桌椅":
            confirmed_has = or_(confirmed_has, confirmed.contains(["桌子", "椅子"]))
        evidence = exists().where(
            HouseFacility.house_id == House.id,
            HouseFacility.source.in_(["listing", "vision"]), HouseFacility.tag == tag,
        )
        if column is not None:
            evidence = or_(column.is_(True), evidence)
        return or_(and_(~unconfirmed, confirmed_has), and_(unconfirmed, evidence))

    def landlord_rows(self, criterion: SearchRequest | None = None, listing_ids: list[int] | None = None):
        if listing_ids == []:
            return []
        stmt = select(LandlordListing).join(House, House.id == LandlordListing.house_id).join(
            HouseFeature, HouseFeature.house_id == House.id,
        ).where(House.source == "landlord", House.is_active.is_(True), LandlordListing.status == "published").options(
            joinedload(LandlordListing.house).joinedload(House.feature),
            joinedload(LandlordListing.house).selectinload(House.images),
            joinedload(LandlordListing.house).selectinload(House.facilities),
            joinedload(LandlordListing.house).selectinload(House.texts),
        )
        if listing_ids is not None:
            stmt = stmt.where(House.id.in_(listing_ids))
        if criterion is not None:
            stmt = stmt.where(House.rent.between(MIN_RENT, MAX_RENT),
                              *self._conditions(criterion, House, HouseFeature, landlord=True))
            if criterion.updated_after is not None:
                stmt = stmt.where(LandlordListing.updated_at >= criterion.updated_after)
            if criterion.updated_before is not None:
                stmt = stmt.where(LandlordListing.updated_at <= criterion.updated_before)
        return [self._landlord_row(row) for row in self.session.scalars(stmt).all()]

    @staticmethod
    def _landlord_row(row):
        """只建立讀取用資料，不修改 ORM 或複製到來源表。"""
        from backend.schemas.landlord import landlord_terms, LANDLORD_TERMS_CATEGORY
        house = row.house
        terms = landlord_terms(house)
        listing_tags = {"陽台" if re.fullmatch(r"\d+陽台", item.tag) else item.tag
                        for item in house.facilities if item.source == "listing"}
        if "桌椅" in listing_tags:
            listing_tags.remove("桌椅")
            listing_tags.update(["桌子", "椅子"])
        tags = set(row.confirmed_facilities) if row.confirmed_facilities is not None else {
            item.tag for item in house.facilities if item.source in ("listing", "vision")
        }
        tags = {"陽台" if re.fullmatch(r"\d+陽台", tag) else tag for tag in tags}
        if "桌椅" in tags:
            tags.remove("桌椅")
            tags.update(["桌子", "椅子"])
        feature = SimpleNamespace(**{c.key: getattr(house.feature, c.key, None) for c in Feature.__table__.columns})
        feature.landlord_equipment_source = "房東已儲存的確認清單" if row.confirmed_facilities is not None else "房東刊登及照片辨識資訊（尚未確認）"
        for key, label in AMENITIES.items():
            if key.startswith("has_"):
                present = {"桌子", "椅子"}.issubset(tags) if key == "has_table" else label in tags
                setattr(feature, key, True if present else None)
        photos = sorted((i for i in house.images if i.media_type == "photo"), key=lambda i: i.sort_order)
        storage = SeaweedFSStorage(None, settings.s3_bucket, settings.s3_public_url or settings.s3_endpoint)
        listing = SimpleNamespace(**{c.key: getattr(house, c.key, None) for c in Listing.__table__.columns})
        listing.updated_at = row.updated_at
        listing.images = [i.storage_key for i in photos]
        listing.image_urls = [storage.url(i.storage_key) for i in photos]
        listing.landlord_record = row
        listing.listing_facilities = sorted(listing_tags)
        listing.equipment_facilities = sorted(tags)
        listing.deposit = f"{row.deposit:,} 元"
        listing.management_fee = ("租金已含管理費" if "管理費" in terms.rent_includes
                                  else f"{row.management_fee:,} 元／月" if row.management_fee else "無")
        has_terms = any(item.category == LANDLORD_TERMS_CATEGORY for item in house.texts)
        listing.rent_includes = "、".join(terms.rent_includes) or ("無" if has_terms else None)
        listing.water_fee = "租金已含水費" if "水費" in terms.rent_includes else terms.water_fee_method
        listing.electricity_fee = "租金已含電費" if "電費" in terms.rent_includes else terms.electricity_fee_method
        return listing, feature

    def map_rows(
        self, criterion: SearchRequest, limit: int
    ) -> tuple[list, bool]:
        """地圖標記用的輕量查詢；多抓一筆判斷是否被截斷，省一次 count。"""
        stmt = (
            self._scope(self._join_features(select(*MAP_COLUMNS)))
            .where(
                *self._conditions(criterion),
                Listing.latitude.is_not(None),
                Listing.longitude.is_not(None),
            )
            # 固定雜湊排序抽樣，避免 id 順序讓早期匯入的行政區佔滿名額。
            # 用 `hashtext()` 而非 `md5()`：同樣是穩定排序，但省掉 128-bit
            # 字串雜湊（PROD 實測 3,001 筆的查詢 77 ms → 50 ms）。碰撞時
            # 用 id 決勝，順序才不會在兩次請求之間跳動。
            .order_by(func.hashtext(Listing.id.cast(Text)), Listing.id)
            .limit(limit + 1)
        )
        rows = list(self.session.execute(stmt).all())
        return rows[:limit], len(rows) > limit

    def rows_for(
        self, listing_ids: list[int], include_delisted: bool = False
    ) -> list[tuple[Listing, Feature, bool]]:
        """收藏／比較用的批次查詢，附上是否已下架。"""
        stmt = self._scope(
            self._join_features(
                select(Listing, Feature, SourceListing.is_active)
            ).where(Listing.id.in_(listing_ids)),
            active=not include_delisted,
        )
        rows = list(self.session.execute(stmt).all())
        # 房東房源即使是收藏查詢也必須維持公開條件；591 舊有下架查詢不變。
        return rows + [(listing, feature, True) for listing, feature in self.landlord_rows(listing_ids=listing_ids)]

    def detail_row(
        self, listing_id: int
    ) -> tuple[Listing, Feature, bool | None] | None:
        """單筆明細；已下架的刊登仍可開啟。"""
        return self.session.execute(
            self._scope(
                self._join_features(
                    select(Listing, Feature, SourceListing.is_active)
                ).where(Listing.id == listing_id),
                active=False,
            )
        ).first()

    def radar_rows(
        self,
        listing_id: int,
        kind: int,
        districts: list[str] | None,
        bedroom_bucket: int | None,
    ):
        """雷達圖的同類樣本：同房型、同行政區與房數（找不到時逐層放寬）。"""
        stmt = self._join_features(
            select(
                Listing.id,
                Listing.rent,
                Feature.area_ping,
                *[getattr(Feature, column) for column in AMENITIES],
            )
        ).where(Listing.id != listing_id, Listing.kind == kind)
        if districts:
            stmt = stmt.where(Feature.district.in_(districts))
        if bedroom_bucket is not None:
            stmt = stmt.where(
                Feature.bedrooms >= 4
                if bedroom_bucket >= 4
                else Feature.bedrooms == bedroom_bucket
            )
        return self.session.execute(self._scope(stmt)).all()

    def rent_values(self, criterion: SearchRequest) -> list[int]:
        stmt = self._scope(
            self._join_features(select(Listing.id, Listing.rent))
        ).where(Listing.rent.is_not(None))
        if criterion.rental_types:
            stmt = stmt.where(Listing.kind.in_(criterion.rental_types))
        if criterion.districts:
            stmt = stmt.where(Feature.district.in_(district_values(criterion.districts)))
        return [rent for _, rent in self.session.execute(stmt.distinct())]

    def rent_median(self, criterion: SearchRequest) -> dict:
        rents = self.rent_values(criterion)
        return {
            "median": round(statistics.median(rents)) if rents else None,
            "count": len(rents),
        }

    def equipment_rent_values(
        self, criterion: SearchRequest, equipment: str, amenity: str | None, *, use_yolo: bool = True
    ) -> list[tuple[int, int, bool]]:
        detected = false()
        if use_yolo:
            detections = listing_detections(
                columns=("listing_id",),
                labels=(equipment,),
                min_confidence=settings.detection_min_confidence,
            )
            detected = exists().where(detections.c.listing_id == Listing.id)
        evidence = or_(getattr(Feature, amenity).is_(True), detected) if amenity else detected
        stmt = self._scope(self._join_features(select(
            Listing.id, Listing.rent, (func.count().filter(evidence) > 0),
        ).select_from(Listing)))
        if criterion.districts:
            stmt = stmt.where(Feature.district.in_(district_values(criterion.districts)))
        if criterion.rental_types:
            stmt = stmt.where(Listing.kind.in_(criterion.rental_types))
        if criterion.area_min is not None:
            stmt = stmt.where(Feature.area_ping >= criterion.area_min)
        if criterion.area_max is not None:
            stmt = stmt.where(Feature.area_ping <= criterion.area_max)
        # 照片使用 EXISTS；特徵資料即使重複，同一房源仍只統計一次。
        return list(self.session.execute(stmt.group_by(Listing.id, Listing.rent)).all())
