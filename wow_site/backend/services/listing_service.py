"""房源卡片、明細、雷達圖與比較。"""

from __future__ import annotations

import re

from backend.config.settings import settings
from backend.landlord import evidence as rules
from backend.landlord.evidence import is_inferred
from backend.models.renovation import ListingRenovation
from backend.models.source import Feature, Listing
from backend.repositories.listing_repository import ListingRepository
from backend.schemas.search import (
    ALL_LABELS,
    FURNITURE,
    KIND_LABELS,
    PERSONAL_DIMENSIONS,
    RADAR_AXES,
    RADAR_MIN_COHORT,
    RENOVATION_TIERS,
    SearchRequest,
    amenity_labels,
    district_values,
    normalize_district,
)
from backend.services import ranking_service as ranking


def image_url(source_listing_id: int | None, position: int) -> str | None:
    """SeaweedFS 上的圖片網址。

    `S3_PUBLIC_URL` 未設定時沿用 `S3_ENDPOINT`（見 docs/design/storage.md）。
    """
    if source_listing_id is None:
        return None
    base = (settings.s3_public_url or settings.s3_endpoint).rstrip("/")
    bucket = settings.s3_bucket.strip("/")
    key = f"591/{source_listing_id}/{source_listing_id}_{position:03d}.jpg"
    return f"{base}/{bucket}/{key}"


# 巷弄／路段等級或未驗證的座標不是門牌位置，地圖上要標成推估值。
APPROXIMATE_PRECISIONS = {
    "unverified",
    "unverified_full_address",
    "street",
    "lane",
    "alley",
}
APPROXIMATE_SOURCES = {"nominatim_lane", "nominatim_street"}


def is_approximate_location(
    precision: str | None, source: str | None
) -> bool:
    return precision in APPROXIMATE_PRECISIONS or source in APPROXIMATE_SOURCES


# 591 有一半的地址只到路段／巷弄（沒有門牌），這種座標算出來的距離只能當參考。
HOUSE_NUMBER = re.compile(r"\d+\s*號")


def has_house_number(address: str | None) -> bool:
    return bool(HOUSE_NUMBER.search(address or ""))


class ListingService:
    def __init__(self, repository: ListingRepository, detections=None) -> None:
        self.repository = repository
        # 房東詳情的影像證據需要另外查 `wow.image_detection`；未注入時
        # 視為「沒有推論資料」，公開查詢仍可運作。
        self.detections = detections

    # ---- 卡片 ----

    def card(
        self,
        listing: Listing,
        feature: Feature,
        present: set[str],
        criterion: SearchRequest,
        transit: dict | None = None,
        renovation: ListingRenovation | None = None,
    ) -> dict:
        matched, preferred_total = self.preferred_match(criterion, present, feature)
        image_count = len(listing.images or [])
        # 房東房源用 `wow.house.id`，可能與 591 的 listing id 撞號，所以不查 listing_transit。
        if getattr(listing, "landlord_record", None) is not None:
            mrt_distance_m = feature.nearest_mrt_distance_m
            bus_distance_m = feature.nearest_bus_distance_m
        else:
            mrt_distance_m = transit.get("mrt_distance_m") if transit else None
            bus_distance_m = transit.get("bus_distance_m") if transit else None
        return {
            "id": listing.id,
            "title": listing.title,
            "rent": listing.rent,
            "kind": listing.kind,
            "rental_type": KIND_LABELS.get(listing.kind or 0),
            "district": normalize_district(feature.district or ""),
            "area_ping": round(feature.area_ping, 2) if feature.area_ping else None,
            "bedrooms": feature.bedrooms,
            "living_rooms": feature.living_rooms,
            "bathrooms": feature.bathrooms,
            "floor": feature.current_floor_start,
            "total_floor": feature.total_floor,
            "mrt_distance_m": mrt_distance_m,
            "bus_distance_m": bus_distance_m,
            "image_url": (
                (listing.image_urls[0] if hasattr(listing, "image_urls")
                 else image_url(listing.fk_source_listing_id, 1)) if image_count else None
            ),
            "image_count": image_count,
            "source_url": listing.source_url,
            "furniture": sorted(label for label in present if label in FURNITURE),
            "amenities": amenity_labels(feature),
            "preferred_hits": len(matched),
            "preferred_total": preferred_total,
            "preferred_matched": matched,
            "inferred": is_inferred(listing),
            "near_place_name": None,
            "near_place_distance_m": None,
            "near_place_approximate": False,
            "near_places": [],
            "source": "landlord" if hasattr(listing, "landlord_record") else "591",
            "updated_at": (
                listing.updated_at.isoformat()
                if getattr(listing, "updated_at", None) is not None
                else None
            ),
            "analysis_status": listing.landlord_record.analysis_status if hasattr(listing, "landlord_record") else None,
            "renovation": (
                {
                    "tier": renovation.tier,
                    "label": RENOVATION_TIERS[renovation.tier],
                    "confidence": round(renovation.probability(renovation.tier), 3),
                }
                if renovation
                else None
            ),
        }

    def marker(self, row) -> dict:
        """地圖標記：只帶畫標記與預覽卡需要的欄位（`row` 來自 `map_rows`）。"""
        return {
            "id": row.id,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "rent": row.rent,
            "district": normalize_district(row.district or ""),
            "area_ping": round(row.area_ping, 2) if row.area_ping else None,
            "rental_type": KIND_LABELS.get(row.kind or 0),
            "image_url": (
                image_url(row.fk_source_listing_id, 1) if row.images else None
            ),
            "amenities": amenity_labels(row, limit=4),
            "approximate": is_approximate_location(
                row.geocode_precision, row.geocode_source
            ),
        }

    @staticmethod
    def preferred_match(
        criterion: SearchRequest, present: set[str], feature: Feature
    ) -> tuple[list[str], int]:
        """家具與設備偏好合併成同一個分數：回 (命中清單, 分母)。"""
        furniture = [
            item.label for item in criterion.furniture if item.role == "preferred"
        ]
        amenities = [
            item.label for item in criterion.amenities if item.role == "preferred"
        ]
        matched = [label for label in furniture if label in present]
        matched += [label for label in amenities if getattr(feature, label)]
        return matched, len(furniture) + len(amenities)

    # ---- 雷達圖 ----

    def radar(
        self,
        listing: Listing,
        feature: Feature,
        transit: dict | None = None,
    ) -> dict | None:
        kind = listing.kind
        if kind not in KIND_LABELS:
            return None

        district = normalize_district(feature.district or "")
        bucket = ranking.bedroom_bucket(feature.bedrooms) if kind == 1 else None
        attempts: list[tuple[bool, bool, int | None]] = []
        if district and bucket is not None:
            attempts.append((True, True, bucket))
        if district:
            attempts.append((True, False, None))
        if bucket is not None:
            attempts.append((False, True, bucket))
        attempts.append((False, False, None))

        seen: set[tuple[bool, bool, int | None]] = set()
        rows = None
        chosen: tuple[bool, bool, int | None] | None = None
        for attempt in attempts:
            if attempt in seen:
                continue
            seen.add(attempt)
            use_district, use_bedroom, bedroom = attempt
            candidate = self.repository.radar_rows(
                listing.id,
                kind,
                district_values([district]) if use_district else None,
                bedroom if use_bedroom else None,
            )
            if len(candidate) >= RADAR_MIN_COHORT:
                rows = candidate
                chosen = attempt
                break

        if rows is None or chosen is None:
            return None

        values = {
            "rent": listing.rent,
            "area": feature.area_ping,
            "rent_per_ping": (
                listing.rent / feature.area_ping
                if listing.rent is not None and feature.area_ping
                else None
            ),
            "mrt": (transit or {}).get("mrt_distance_m"),
            "amenities": ranking.amenity_count(feature),
        }
        cohort_transit = self.repository.transit_map([row[0] for row in rows])
        cohort_values = {
            "rent": [row[1] for row in rows if row[1] is not None],
            "area": [row[2] for row in rows if row[2] is not None],
            "rent_per_ping": [
                row[1] / row[2] for row in rows if row[1] is not None and row[2]
            ],
            "mrt": [
                cohort_transit[row[0]]["mrt_distance_m"]
                for row in rows
                if cohort_transit.get(row[0], {}).get("mrt_distance_m") is not None
            ],
            "amenities": [sum(1 for value in row[3:] if value) for row in rows],
        }

        axes = []
        for key, label, better in RADAR_AXES:
            value = values[key]
            candidates = cohort_values[key]
            score = (
                ranking.radar_score(candidates, value, better)
                if value is not None and candidates
                else None
            )
            axes.append(
                {
                    "key": key,
                    "label": label,
                    "value": value,
                    "score": score,
                    "better": better,
                }
            )

        if sum(axis["score"] is not None for axis in axes) < 3:
            return None

        use_district, use_bedroom, bedroom = chosen
        scope = district if use_district else "雙北"
        label = f"{scope}・{KIND_LABELS[kind]}"
        if use_bedroom and bedroom is not None:
            bedroom_label = "4房以上" if bedroom >= 4 else f"{bedroom}房"
            label += f"・{bedroom_label}"

        return {
            "cohort": {
                "label": label,
                "sample_size": len(rows),
                "fallback": chosen != attempts[0],
            },
            "axes": axes,
        }

    # ---- 批次卡片 ----

    def cards_for(
        self,
        listing_ids: list[int],
        include_radar: bool = False,
        include_delisted: bool = False,
    ) -> list[dict]:
        rows = self.repository.rows_for(
            listing_ids, include_delisted=include_delisted
        )
        found = {
            listing.id: (listing, feature, active)
            for listing, feature, active in rows
        }
        if len(found) != len(set(listing_ids)):
            raise ValueError("部分房屋不存在或不在可推薦範圍")

        present = self.repository.counts(listing_ids, ALL_LABELS)
        transit = self.repository.transit_map(listing_ids)
        inferred = self.repository.inferred_ids(listing_ids)
        renovation = self.repository.renovation_map(listing_ids)

        items = []
        for listing_id in listing_ids:
            listing, feature, active = found[listing_id]
            card = {
                **self.card(
                    listing,
                    feature,
                    present.get(listing_id, set()),
                    SearchRequest(),
                    transit.get(listing_id),
                    renovation.get(listing_id),
                ),
                "inferred": is_inferred(listing, listing_id in inferred),
                "delisted": active is False,
            }
            if include_radar:
                card["radar"] = self.radar(listing, feature, transit.get(listing_id))
            items.append(card)
        return items

    # ---- 明細 ----

    def detail(self, listing_id: int) -> dict | None:
        landlord = self.repository.landlord_rows(listing_ids=[listing_id])
        if landlord:
            listing, feature = landlord[0]
            return self._landlord_detail(listing, feature)
        row = self.repository.detail_row(listing_id)
        if row is None:
            return None
        listing, feature, active = row

        present, evidence = self.repository.furniture_evidence(listing_id)
        images = [
            {
                "position": position,
                "url": image_url(listing.fk_source_listing_id, position),
            }
            for position, _ in enumerate(listing.images or [], start=1)
        ]
        inference = self.repository.inference_for(listing_id)
        transit = self.repository.transit_map([listing_id]).get(listing_id)
        renovation = self.repository.renovation_map([listing_id]).get(listing_id)

        return {
            **self.card(listing, feature, present, SearchRequest(), transit, renovation),
            "description": listing.description,
            "full_address": listing.full_address,
            "latitude": listing.latitude,
            "longitude": listing.longitude,
            "approximate": is_approximate_location(
                listing.geocode_precision, listing.geocode_source
            ),
            "upload_date": (
                listing.upload_date.isoformat() if listing.upload_date else None
            ),
            "rental_period": listing.rental_period,
            "deposit": listing.deposit,
            "management_fee": listing.management_fee,
            "water_fee": listing.water_fee,
            "electricity_fee": listing.electricity_fee,
            "rent_includes": listing.rent_includes,
            "service_fee": listing.service_fee,
            "parking_fee": listing.parking_fee,
            "mrt_station": (
                {
                    "station_key": transit.get("mrt_station_key"),
                    "name": transit.get("mrt_station_name"),
                    "distance_m": transit.get("mrt_distance_m"),
                }
                if transit and transit.get("mrt_distance_m") is not None
                else None
            ),
            "bus_stop": (
                {
                    "stop_uid": transit.get("bus_stop_uid"),
                    "name": transit.get("bus_stop_name"),
                    "distance_m": transit.get("bus_distance_m"),
                }
                if transit and transit.get("bus_distance_m") is not None
                else None
            ),
            "radar": self.radar(listing, feature, transit),
            "inferred": inference is not None,
            "delisted": active is False,
            "images": images,
            "furniture_present": {label: label in present for label in ALL_LABELS},
            "furniture_evidence": evidence,
            "inference": (
                {
                    "model": inference.model,
                    "inferred_at": (
                        inference.inferred_at.isoformat()
                        if inference.inferred_at
                        else None
                    ),
                    "image_count": inference.image_count,
                }
                if inference is not None
                else None
            ),
            "source": "591",
            "equipment_facilities": [],
            "confirmed_facilities": None,
        }

    def _landlord_inference(self, row):
        if self.detections is None:
            return {}, None, "unconfirmed"
        return rules.landlord_inference(row, self.detections.landlord_detection_rows(row))

    def _landlord_detail(self, listing, feature):
        from backend.schemas.landlord import landlord_terms
        terms = landlord_terms(listing.landlord_record.house)
        present = {label for label in ALL_LABELS if FURNITURE[label] in listing.equipment_facilities}
        evidence, inference, review_status = self._landlord_inference(listing.landlord_record)
        stops = listing.landlord_record.house.stops
        mrt = next((stop for stop in stops if stop.mode == "mrt"), None)
        bus = next((stop for stop in stops if stop.mode == "bus"), None)
        return {
            **self.card(listing, feature, present, SearchRequest()),
            **{key: getattr(listing, key) for key in (
                "description", "full_address", "latitude", "longitude", "rental_period", "deposit",
                "management_fee", "water_fee", "electricity_fee", "rent_includes", "service_fee", "parking_fee",
            )},
            "upload_date": listing.upload_date.isoformat() if listing.upload_date else None,
            "approximate": is_approximate_location(listing.geocode_precision, listing.geocode_source),
            "mrt_station": (
                {"station_key": None, "name": mrt.name, "distance_m": mrt.distance_m}
                if mrt else None
            ),
            "bus_stop": (
                {"stop_uid": None, "name": bus.name, "distance_m": bus.distance_m}
                if bus else None
            ),
            # 同一套樣本與門檻；設備軸仍使用刊登欄位，不將影像或人工確認當作原始欄位。
            "radar": self.radar(listing, listing.landlord_record.house.feature),
            "images": [{"position": i, "url": url} for i, url in enumerate(listing.image_urls, 1)],
            # 人工設備清單不是影像證據，也不產生示範品質評分。
            "furniture_present": {name: True for name in evidence},
            "furniture_evidence": evidence, "inference": inference,
            "inferred": inference is not None,
            "analysis_status": listing.landlord_record.analysis_status,
            "review_status": review_status,
            "source": "landlord", "equipment_facilities": listing.equipment_facilities,
            "listing_facilities": listing.listing_facilities,
            "confirmed_facilities": listing.landlord_record.confirmed_facilities,
            "landlord_contact": ({
                "name": listing.landlord_record.contact_name,
                "phone": listing.landlord_record.contact_phone,
                "role": listing.landlord_record.contact_role,
                "hours": listing.landlord_record.contact_hours or None,
            } if terms.publish_contact else None),
        }

    # ---- 比較 ----

    def compare(self, listing_ids: list[int]) -> list[dict]:
        if not 1 <= len(listing_ids) <= 4:
            raise ValueError("比較需要 1 至 4 間房屋")
        return self.cards_for(listing_ids, include_delisted=True)

    def personal_compare(
        self,
        listing_ids: list[int],
        criterion: SearchRequest | None = None,
    ) -> dict:
        if not 1 <= len(listing_ids) <= 4:
            raise ValueError("比較需要 1 至 4 間房屋")

        cards = self.cards_for(
            listing_ids, include_radar=True, include_delisted=True
        )
        rents = [card["rent"] for card in cards]
        budget = (
            criterion.rent_max
            if criterion is not None
            and criterion.rent_max is not None
            and criterion.rent_max > 0
            else None
        )

        for card in cards:
            radar = card.pop("radar", None)
            scores = ranking.radar_scores(card, radar)
            scores["rent_burden"] = ranking.rent_burden_score(
                card["rent"], budget, rents
            )
            card["scores"] = scores
            card["quality"] = ranking.quality_score(scores)
            card["cohort"] = radar["cohort"] if radar else None
            card["hard"] = ranking.hard_checks(card, criterion)
            area = ranking.valid_area(card.get("area_ping"))
            card["rent_context"] = {
                "per_ping": round(card["rent"] / area) if area else None,
                "cohort_percentile": (
                    next(
                        (
                            axis["score"]
                            for axis in radar["axes"]
                            if axis["key"] == "rent"
                        ),
                        None,
                    )
                    if radar
                    else None
                ),
            }
            card["confirm"] = ranking.confirm_notes(card, radar)

        common = [
            key
            for key, _ in PERSONAL_DIMENSIONS
            if all(card["scores"].get(key) is not None for card in cards)
        ]
        excluded = []
        for key, label in PERSONAL_DIMENSIONS:
            if key in common:
                continue
            missing = [
                card["id"] for card in cards if card["scores"].get(key) is None
            ]
            if key == "traffic":
                reason = f"{len(missing)} 間缺少有效的捷運距離或同類百分位"
            elif key == "space":
                reason = f"{len(missing)} 間缺少有效坪數或同類百分位"
            else:
                reason = f"{len(missing)} 間缺少可用的同類百分位"
            excluded.append(
                {
                    "key": key,
                    "label": label,
                    "reason": reason,
                    "listing_ids": missing,
                }
            )

        return {
            "items": cards,
            "common_dimensions": common,
            "excluded_dimensions": excluded,
            "rent_summary": {
                "min": min(rents) if rents else None,
                "median": ranking.median(rents),
                "max": max(rents) if rents else None,
                "mixed_types": len({card["kind"] for card in cards}) > 1,
            },
            "applied_criteria": (
                criterion.model_dump(
                    mode="json", exclude={"page", "page_size", "keywords"}
                )
                if ranking.has_hard_criteria(criterion)
                else None
            ),
            "rankable": len(cards) >= 2 and len(common) >= 2,
        }

    def amenities(self, listing_ids: list[int]) -> list[dict]:
        return [
            {
                "id": card["id"],
                "rental_type": card["rental_type"],
                "district": card["district"],
                "rent": card["rent"],
                "amenities": card["amenities"],
            }
            for card in self.cards_for(listing_ids, include_delisted=True)
        ]
