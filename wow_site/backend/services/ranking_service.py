"""排名與比較的純計算（不碰資料庫）。

移植自 wow-take5 的 `search.py`；維持原本的分數與門檻，方便與舊系統對照。
"""

from __future__ import annotations

import statistics

from backend.models.source import Feature
from backend.schemas.search import (
    AMENITIES,
    AREA_PRIORITY_DEFAULT,
    AREA_PRIORITY_LABELS,
    AREA_PRIORITY_OPTIONS,
    BASIC_ITEM_WEIGHTS,
    DISTANCE_PRIORITY_DEFAULTS,
    FURNITURE,
    HIGH_FLOOR_DEFAULT,
    KIND_LABELS,
    MAX_AREA_PING,
    MAX_BUS_DISTANCE_M,
    MAX_MRT_DISTANCE_M,
    PERSONAL_DIMENSIONS,
    PRIORITY_LABELS,
    PRIORITY_WEIGHTS,
    QUANTITY_ADVANTAGE_RANGES,
    QUANTITY_PRIORITY_DEFAULTS,
    RADAR_AXES,
    SPECIAL_FLOOR_TYPES,
    PriorityCondition,
    SearchPreferences,
    SearchRequest,
)

# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def valid_area(value: float | None) -> float | None:
    if value is None or not 0 < value <= MAX_AREA_PING:
        return None
    return value


def valid_mrt(value: int | None) -> int | None:
    if value is None or not 0 <= value <= MAX_MRT_DISTANCE_M:
        return None
    return value


def valid_bus(value: int | None) -> int | None:
    if value is None or not 0 <= value <= MAX_BUS_DISTANCE_M:
        return None
    return value


def median(values: list[int]) -> int | None:
    return round(statistics.median(values)) if values else None


def label_for(key: str) -> str:
    return AMENITIES.get(key) or FURNITURE.get(key) or key


def amenity_count(feature: Feature) -> int:
    return sum(1 for column in AMENITIES if getattr(feature, column))


def bedroom_bucket(bedrooms: int | None) -> int | None:
    if bedrooms is None:
        return None
    return 4 if bedrooms >= 4 else bedrooms


def radar_score(values: list[float], value: float, better: str) -> int:
    below = sum(1 for item in values if item < value)
    equal = sum(1 for item in values if item == value)
    percentile = 100 * (below + 0.5 * equal) / len(values)
    return round(percentile if better == "higher" else 100 - percentile)


# ---------------------------------------------------------------------------
# 基本條件（設備權重）
# ---------------------------------------------------------------------------


def basic_item_status(
    key: str, feature: Feature, present: set[str], inferred: bool
) -> tuple[str, str]:
    landlord_source = getattr(feature, "landlord_equipment_source", None)
    if landlord_source:
        marked = bool(getattr(feature, key, False)) if key in AMENITIES else key in present
        return ("matched", landlord_source) if marked else ("unknown", "房東資料未列出（不代表沒有）")
    if key in AMENITIES:
        if getattr(feature, key, False):
            return "matched", "591 標示"
        return "unknown", "591 未標示（不代表沒有）"
    if not inferred:
        return "unknown", "照片尚未推論"
    if key in present:
        return "matched", "照片偵測到"
    return "not_matched", "照片未偵測到"


def basic_requirement_score(
    feature: Feature,
    present: set[str],
    inferred: bool,
    criterion: SearchRequest,
    *,
    detailed: bool = True,
) -> dict:
    """偏好家具／設備的達成率（0–40）。

    `detailed=False` 時不建 `items`：排序只需要分數，兩萬多筆候選不必為
    每一筆留下 evidence 字串。
    """
    selected = []
    seen = set()
    for item in [*criterion.amenities, *criterion.furniture]:
        if item.role != "preferred":
            continue
        if item.label in BASIC_ITEM_WEIGHTS and item.label not in seen:
            seen.add(item.label)
            selected.append(item)

    items = []
    selected_weight = 0.0
    matched_weight = 0.0
    known_weight = 0.0
    for item in selected:
        weight = BASIC_ITEM_WEIGHTS[item.label]
        status, evidence = basic_item_status(item.label, feature, present, inferred)
        selected_weight += weight
        if status == "matched":
            matched_weight += weight
            known_weight += weight
        elif status == "not_matched":
            known_weight += weight
        if detailed:
            items.append(
                {
                    "key": item.label,
                    "label": label_for(item.label),
                    "role": item.role,
                    "weight": weight,
                    "status": status,
                    "evidence": evidence,
                }
            )

    raw_score = 40.0 * matched_weight / selected_weight if selected_weight else 0.0
    return {
        "score": round(raw_score, 2),
        "raw_score": raw_score,
        "max_score": 40,
        "selected_weight": selected_weight,
        "matched_weight": matched_weight,
        "coverage": (
            round(known_weight / selected_weight, 2) if selected_weight else None
        ),
        "items": items,
    }


# ---------------------------------------------------------------------------
# 優先條件
# ---------------------------------------------------------------------------


def floor_ratio(feature: Feature) -> tuple[float | None, str | None]:
    floor_type = getattr(feature, "floor_type", None)
    if floor_type in SPECIAL_FLOOR_TYPES:
        return None, "na"
    if floor_type == "range":
        return None, "unknown"
    ratio = getattr(feature, "floor_ratio", None)
    if ratio is None:
        return None, "unknown"
    return clamp(float(ratio)), None


def _median(values: list[float]) -> float | None:
    return float(statistics.median(values)) if values else None


def candidate_medians(rows) -> dict[str, float | None]:
    """本次候選的中位數，作為「相對優勢」的比較基準。

    `rows` 是 `(feature, mrt_distance_m, bus_distance_m)` 的序列；呼叫端用
    `rank_rows()` 的輕量欄位即可，不必水合 ORM 物件。
    """
    def values(attr: str, validator=None) -> list[float]:
        found = []
        for feature, _, _ in rows:
            value = getattr(feature, attr, None)
            if validator is not None:
                value = validator(value)
            if value is not None:
                found.append(float(value))
        return found

    def transit_values(index: int) -> list[float]:
        found = []
        for row in rows:
            value = row[index]
            if value is not None:
                found.append(float(value))
        return found

    floors = []
    for feature, _, _ in rows:
        ratio, _ = floor_ratio(feature)
        if ratio is not None:
            floors.append(ratio)

    return {
        "bedrooms": _median(values("bedrooms")),
        "bathrooms": _median(values("bathrooms")),
        "living_rooms": _median(values("living_rooms")),
        "area": _median(values("area_ping", valid_area)),
        "mrt_500": _median(transit_values(1)),
        "bus_500": _median(transit_values(2)),
        "floor_ratio": _median(floors),
    }


def _unknown_priority(
    evidence: str,
    *,
    value=None,
    threshold=None,
    median=None,
) -> dict:
    return {
        "ratio": 0.5,
        "status": "unknown",
        "requirement_fit": None,
        "relative_advantage": None,
        "value": value,
        "threshold": threshold,
        "median": median,
        "evidence": [evidence],
    }


def priority_condition(
    cond: PriorityCondition,
    feature: Feature,
    medians: dict,
    transit: dict | None = None,
    *,
    detailed: bool = True,
) -> dict:
    key = cond.key
    label = PRIORITY_LABELS[key]

    if key in ("elevator", "parking"):
        source = getattr(feature, "landlord_equipment_source", "591")
        attr = "has_elevator" if key == "elevator" else "has_parking"
        marked = bool(getattr(feature, attr, False))
        if marked:
            return {
                "ratio": 1.0,
                "status": "matched",
                "requirement_fit": 1.0,
                "relative_advantage": None,
                "value": True,
                "threshold": None,
                "median": None,
                "evidence": [f"591 標示有{label}" if source == "591" else f"{source}：{label}"],
            }
        return _unknown_priority(f"{source} 未標示{label}（不代表沒有）", value=False)

    if key in QUANTITY_PRIORITY_DEFAULTS:
        threshold = (
            cond.threshold
            if cond.threshold is not None
            else QUANTITY_PRIORITY_DEFAULTS[key]
        )
        value = getattr(feature, key, None)
        median = medians.get(key)
        if value is None:
            return _unknown_priority(f"缺失{label}", threshold=threshold, median=median)
        fit = 1.0 if value >= threshold else 0.0
        advantage = (
            clamp((float(value) - median) / QUANTITY_ADVANTAGE_RANGES[key])
            if median is not None
            else 0.0
        )
        evidence = (
            []
            if not detailed
            else [f"{label} {value}，{'符合' if fit else '未達'}至少 {threshold}"]
        )
        if detailed and median is not None:
            evidence.append(f"本次候選中位數 {median:g}")
            if advantage > 0:
                evidence.append("高於本次候選中位數")
        return {
            "ratio": 0.7 * fit + 0.3 * advantage,
            "status": "matched" if fit else "not_matched",
            "requirement_fit": fit,
            "relative_advantage": round(advantage, 3),
            "value": value,
            "threshold": threshold,
            "median": median,
            "evidence": evidence,
        }

    if key == "area":
        threshold = (
            cond.threshold
            if cond.threshold is not None
            else AREA_PRIORITY_DEFAULT
        )
        area = valid_area(getattr(feature, "area_ping", None))
        median = medians.get("area")
        if area is None:
            return _unknown_priority(
                "缺少有效坪數", threshold=threshold, median=median
            )

        index = AREA_PRIORITY_OPTIONS.index(threshold)
        if index == 0:
            fit = area <= AREA_PRIORITY_OPTIONS[1]
        elif index == len(AREA_PRIORITY_OPTIONS) - 1:
            fit = area > threshold
        else:
            fit = threshold < area <= AREA_PRIORITY_OPTIONS[index + 1]

        band = AREA_PRIORITY_LABELS.get(threshold, f"{threshold} 坪")
        evidence = (
            []
            if not detailed
            else [f"坪數 {area:g} 坪，{'符合' if fit else '未達'} {band}"]
        )
        if detailed and median is not None:
            evidence.append(f"本次候選中位數 {median:g} 坪")
        return {
            "ratio": 1.0 if fit else 0.0,
            "status": "matched" if fit else "not_matched",
            "requirement_fit": 1.0 if fit else 0.0,
            "relative_advantage": None,
            "value": area,
            "threshold": threshold,
            "median": median,
            "evidence": evidence,
        }

    if key in ("mrt_500", "bus_500"):
        transport = "捷運" if key == "mrt_500" else "公車"
        threshold = (
            cond.threshold
            if cond.threshold is not None
            else DISTANCE_PRIORITY_DEFAULTS[key]
        )
        value = None
        place_name = None
        if transit:
            if key == "mrt_500":
                value = transit.get("mrt_distance_m")
                place_name = transit.get("mrt_station_name")
            else:
                value = transit.get("bus_distance_m")
                place_name = transit.get("bus_stop_name")
        median = medians.get(key)
        if value is None:
            return _unknown_priority(
                f"缺少{transport}距離", threshold=threshold, median=median
            )
        fit = 1.0 if value <= threshold else 0.0
        advantage = (
            clamp((median - value) / max(median, 1.0)) if median is not None else 0.0
        )
        place = f"{place_name}" if place_name else transport
        evidence = (
            []
            if not detailed
            else [f"距離{place} {value}m，{'符合' if fit else '未達'} ≤{threshold}m"]
        )
        if detailed and median is not None:
            evidence.append(f"本次候選中位數 {median:g}m")
            if advantage > 0:
                evidence.append("比本次候選中位數更近")
        return {
            "ratio": 0.7 * fit + 0.3 * advantage,
            "status": "matched" if fit else "not_matched",
            "requirement_fit": fit,
            "relative_advantage": round(advantage, 3),
            "value": value,
            "threshold": threshold,
            "median": median,
            "place_name": place_name,
            "evidence": evidence,
        }

    if key == "high_floor":
        threshold = (
            cond.threshold if cond.threshold is not None else HIGH_FLOOR_DEFAULT
        )
        floor_type = getattr(feature, "floor_type", None)
        current_floor = getattr(feature, "current_floor_start", None)
        total_floor = getattr(feature, "total_floor", None)
        median = medians.get("floor_ratio")
        if floor_type in SPECIAL_FLOOR_TYPES:
            return {
                "ratio": 0.0,
                "status": "na",
                "requirement_fit": None,
                "relative_advantage": None,
                "value": current_floor,
                "threshold": threshold,
                "median": median,
                "evidence": ["特殊樓層不適用高樓層條件"],
            }
        if floor_type == "range" or current_floor is None:
            reason = (
                "樓層為區間，無法判定至少幾樓"
                if floor_type == "range"
                else "缺少實際樓層"
            )
            return _unknown_priority(
                reason,
                value=current_floor,
                threshold=threshold,
                median=median,
            )

        fit = 1.0 if current_floor >= threshold else 0.0
        ratio_value, _ = floor_ratio(feature)
        if ratio_value is None or median is None:
            advantage = 0.0
        else:
            advantage = clamp((ratio_value - median) / max(1.0 - median, 1e-9))
        evidence = [] if not detailed else [
            f"實際樓層 {current_floor}/{total_floor if total_floor is not None else '?'} 樓",
            f"{'符合' if fit else '未達'}至少 {threshold} 樓",
        ]
        if detailed:
            if ratio_value is None:
                evidence.append("缺少樓層比例，相對優勢以 0 計")
            else:
                evidence.append(f"樓層比例 {ratio_value:.2f}")
            if median is not None:
                evidence.append(f"本次候選中位數 {median:.2f}")
            else:
                evidence.append("缺少樓層比例中位數，相對優勢以 0 計")
        return {
            "ratio": 0.7 * fit + 0.3 * advantage,
            "status": "matched" if fit else "not_matched",
            "requirement_fit": fit,
            "relative_advantage": round(advantage, 3),
            "value": current_floor,
            "threshold": threshold,
            "median": median,
            "evidence": evidence,
        }

    ratio_value, floor_status = floor_ratio(feature)
    threshold = 0.5
    median = medians.get("floor_ratio")
    if floor_status == "na":
        return {
            "ratio": 0.0,
            "status": "na",
            "requirement_fit": None,
            "relative_advantage": None,
            "value": None,
            "threshold": threshold,
            "median": median,
            "evidence": ["特殊樓層不適用低樓層條件"],
        }
    if ratio_value is None:
        return _unknown_priority("缺少樓層比例", threshold=threshold, median=median)
    fit = 1.0 if ratio_value < threshold else 0.0
    advantage = (
        clamp((median - ratio_value) / max(median, 1e-9))
        if median is not None
        else 0.0
    )
    evidence = (
        []
        if not detailed
        else [f"樓層比例 {ratio_value:.2f}，{'符合' if fit else '未達'}低樓層"]
    )
    if detailed:
        if median is not None:
            evidence.append(f"本次候選中位數 {median:.2f}")
            if advantage > 0:
                evidence.append("比本次候選中位數更低")
    return {
        "ratio": 0.7 * fit + 0.3 * advantage,
        "status": "matched" if fit else "not_matched",
        "requirement_fit": fit,
        "relative_advantage": round(advantage, 3),
        "value": round(ratio_value, 3),
        "threshold": threshold,
        "median": median,
        "evidence": evidence,
    }


def priority_preference_score(
    feature: Feature,
    preferences: SearchPreferences,
    medians: dict,
    transit: dict | None = None,
    *,
    detailed: bool = True,
) -> dict:
    weights = PRIORITY_WEIGHTS[len(preferences.priorities)]
    items = []
    total = 0.0
    known_weight = 0.0
    unknown_keys = []
    na_keys = []
    for index, cond in enumerate(preferences.priorities):
        weight = weights[index]
        max_score = 60.0 * weight
        result = priority_condition(
            cond, feature, medians, transit, detailed=detailed
        )
        score = max_score * result["ratio"]
        total += score
        if result["status"] == "unknown":
            unknown_keys.append(cond.key)
        if result["status"] == "na":
            na_keys.append(cond.key)
        if result["status"] in ("matched", "not_matched"):
            known_weight += max_score
        if detailed:
            items.append(
                {
                    "rank": index + 1,
                    "key": cond.key,
                    "label": PRIORITY_LABELS[cond.key],
                    "weight": weight,
                    "max_score": round(max_score, 2),
                    "condition_score": round(score, 2),
                    "requirement_fit": result["requirement_fit"],
                    "relative_advantage": result["relative_advantage"],
                    "status": result["status"],
                    "value": result["value"],
                    "threshold": result["threshold"],
                    "median": result["median"],
                    "place_name": result.get("place_name"),
                    "evidence": result["evidence"],
                }
            )
    total = clamp(total, 0.0, 60.0)
    return {
        "score": round(total, 2),
        "raw_score": total,
        "max_score": 60,
        "coverage": round(known_weight / 60.0, 2),
        "unknown_keys": unknown_keys,
        "na_keys": na_keys,
        "items": items,
    }


def rank_sort_score(
    feature: Feature,
    present: set[str],
    inferred: bool,
    criterion: SearchRequest,
    preferences: SearchPreferences,
    medians: dict,
    transit: dict | None = None,
) -> tuple[float, float, int]:
    """排序用的分數；不建立 evidence／items。

    回 `(basic.raw + priority.raw, priority.raw, unknown 數量)`。排序鍵與
    `rank_candidate()` 完全相同，只是不為兩萬多筆候選留卡片要用的細節。
    """
    basic = basic_requirement_score(
        feature, present, inferred, criterion, detailed=False
    )
    priority = priority_preference_score(
        feature, preferences, medians, transit, detailed=False
    )
    return (
        basic["raw_score"] + priority["raw_score"],
        priority["raw_score"],
        len(priority["unknown_keys"]),
    )


def rank_candidate(
    feature: Feature,
    present: set[str],
    inferred: bool,
    criterion: SearchRequest,
    preferences: SearchPreferences,
    medians: dict,
    transit: dict | None = None,
) -> dict:
    basic = basic_requirement_score(feature, present, inferred, criterion)
    priority = priority_preference_score(feature, preferences, medians, transit)
    final = clamp(basic["raw_score"] + priority["raw_score"], 0.0, 100.0)
    return {
        "final_score": round(final, 2),
        "basic_score": basic["score"],
        "priority_score": priority["score"],
        "basic": basic,
        "priority": priority,
        "unknown": priority["unknown_keys"],
        "coverage": priority["coverage"],
        "reliable": priority["coverage"] >= 0.6,
    }


# ---------------------------------------------------------------------------
# 硬性條件檢查（比較頁）
# ---------------------------------------------------------------------------


def has_hard_criteria(criterion: SearchRequest | None) -> bool:
    if criterion is None:
        return False
    if criterion.rent_min is not None and criterion.rent_min > 0:
        return True
    if criterion.rent_max is not None and criterion.rent_max > 0:
        return True
    if criterion.rental_types and set(criterion.rental_types) != set(KIND_LABELS):
        return True
    if criterion.districts:
        return True
    if any(
        getattr(criterion, key) is not None
        for key in ("bedrooms", "living_rooms", "bathrooms", "area_min", "area_max")
    ):
        return True
    return any(
        item.role == "required" for item in [*criterion.furniture, *criterion.amenities]
    )


def rent_burden_score(rent: int, budget: int | None, rents: list[int]) -> int:
    if budget is not None and budget > 0:
        return max(0, min(100, round(100 * (budget - rent) / budget)))
    minimum = min(rents) if rents else rent
    maximum = max(rents) if rents else rent
    if maximum <= minimum:
        return 100
    return max(0, min(100, round(100 * (maximum - rent) / (maximum - minimum))))


def radar_scores(card: dict, radar: dict | None) -> dict[str, int | None]:
    axes = {axis["key"]: axis["score"] for axis in radar["axes"]} if radar else {}
    return {
        "traffic": (
            axes.get("mrt")
            if valid_mrt(card.get("mrt_distance_m")) is not None
            else None
        ),
        "equipment": axes.get("amenities"),
        "space": (
            axes.get("area") if valid_area(card.get("area_ping")) is not None else None
        ),
    }


def quality_score(scores: dict[str, int | None]) -> dict:
    space = scores.get("space")
    equipment = scores.get("equipment")
    score = (
        round((space + equipment) / 2)
        if space is not None and equipment is not None
        else None
    )
    return {"score": score, "parts": {"space": space, "equipment": equipment}}


def _hard_check(key: str, label: str, status: str, evidence: str, source: str):
    return {
        "key": key,
        "label": label,
        "status": status,
        "evidence": evidence,
        "source": source,
    }


def _rooms_label(criterion: SearchRequest) -> str:
    parts = []
    for key, suffix in (("bedrooms", "房"), ("living_rooms", "廳"), ("bathrooms", "衛")):
        value = getattr(criterion, key)
        if value is not None:
            parts.append(f"{value} {suffix}")
    return "格局：至少 " + "、".join(parts)


def hard_checks(card: dict, criterion: SearchRequest | None) -> dict:
    if not has_hard_criteria(criterion):
        return {"status": "none", "checks": []}

    checks = []
    rent_max = criterion.rent_max
    if rent_max is not None and rent_max > 0:
        checks.append(
            _hard_check(
                "rent",
                f"租金上限 {rent_max:,}",
                "pass" if card["rent"] <= rent_max else "fail",
                f"{card['rent']:,} 元",
                "591 刊登",
            )
        )

    if criterion.rental_types and set(criterion.rental_types) != set(KIND_LABELS):
        labels = "、".join(
            KIND_LABELS[kind] for kind in criterion.rental_types if kind in KIND_LABELS
        )
        checks.append(
            _hard_check(
                "rental_type",
                f"房屋類型：{labels}",
                "pass" if card["kind"] in criterion.rental_types else "fail",
                card.get("rental_type") or "未知",
                "591 刊登",
            )
        )

    if criterion.districts:
        checks.append(
            _hard_check(
                "district",
                "行政區：" + "、".join(criterion.districts),
                "pass" if card["district"] in criterion.districts else "fail",
                card.get("district") or "未知",
                "591 刊登",
            )
        )

    room_keys = ("bedrooms", "living_rooms", "bathrooms")
    if any(getattr(criterion, key) is not None for key in room_keys):
        if card["kind"] != 1:
            checks.append(
                _hard_check(
                    "rooms",
                    _rooms_label(criterion),
                    "na",
                    "僅整層住家適用",
                    "591 刊登",
                )
            )
        else:
            missing = [
                key
                for key in room_keys
                if getattr(criterion, key) is not None and card.get(key) is None
            ]
            if missing:
                status = "unknown"
            else:
                status = (
                    "pass"
                    if all(
                        getattr(criterion, key) is None
                        or card.get(key) >= getattr(criterion, key)
                        for key in room_keys
                    )
                    else "fail"
                )
            evidence = "/".join(
                str(card.get(key)) if card.get(key) is not None else "?"
                for key in room_keys
            )
            checks.append(
                _hard_check("rooms", _rooms_label(criterion), status, evidence, "591 刊登")
            )

    if criterion.area_min is not None or criterion.area_max is not None:
        area = valid_area(card.get("area_ping"))
        if area is None:
            status = "unknown"
            evidence = "缺少有效坪數"
        else:
            status = "pass"
            if criterion.area_min is not None and area < criterion.area_min:
                status = "fail"
            if criterion.area_max is not None and area > criterion.area_max:
                status = "fail"
            evidence = f"{area} 坪"
        range_label = "坪數"
        if criterion.area_min is not None and criterion.area_max is not None:
            range_label = f"坪數 {criterion.area_min}–{criterion.area_max}"
        elif criterion.area_min is not None:
            range_label = f"坪數 ≥ {criterion.area_min}"
        elif criterion.area_max is not None:
            range_label = f"坪數 ≤ {criterion.area_max}"
        checks.append(
            _hard_check("area", range_label, status, evidence, "591 刊登／特徵資料")
        )

    for item in criterion.amenities:
        if item.role != "required":
            continue
        name = AMENITIES.get(item.label, item.label)
        present = name in card.get("amenities", [])
        checks.append(
            _hard_check(
                f"amenity_{item.label}",
                f"必要設備：{name}",
                "pass" if present else "unknown",
                "591 已標示" if present else "591 未標示（不代表沒有）",
                "591 設備標示",
            )
        )

    for item in criterion.furniture:
        if item.role != "required":
            continue
        name = FURNITURE.get(item.label, item.label)
        if not card.get("inferred"):
            status = "unknown"
            evidence = "尚未完成影像推論"
        elif item.label in card.get("furniture", []):
            status = "pass"
            evidence = "影像偵測到（未人工確認）"
        else:
            status = "unknown"
            evidence = "影像未偵測到（不代表沒有）"
        checks.append(
            _hard_check(
                f"furniture_{item.label}",
                f"必要家具：{name}",
                status,
                evidence,
                "YOLO 影像",
            )
        )

    statuses = [check["status"] for check in checks]
    if "fail" in statuses:
        status = "fail"
    elif "unknown" in statuses:
        status = "unknown"
    else:
        status = "pass"
    return {"status": status, "checks": checks}


def confirm_notes(card: dict, radar: dict | None) -> list[str]:
    notes = []
    if not card.get("inferred"):
        if card.get("image_count", 0) == 0:
            notes.append("刊登沒有照片，無法進行家具辨識")
        else:
            notes.append("家具尚未完成影像推論")
    if radar is None:
        notes.append("同類樣本不足，無法計算交通、設備與空間百分位")
    if valid_mrt(card.get("mrt_distance_m")) is None:
        notes.append("缺少有效的捷運距離")
    if valid_area(card.get("area_ping")) is None:
        notes.append("缺少有效坪數")
    return list(dict.fromkeys(notes))


__all__ = [
    "PERSONAL_DIMENSIONS",
    "RADAR_AXES",
    "amenity_count",
    "basic_requirement_score",
    "bedroom_bucket",
    "candidate_medians",
    "clamp",
    "confirm_notes",
    "hard_checks",
    "has_hard_criteria",
    "label_for",
    "median",
    "priority_condition",
    "priority_preference_score",
    "quality_score",
    "radar_score",
    "radar_scores",
    "rank_candidate",
    "rent_burden_score",
    "valid_area",
    "valid_bus",
    "valid_mrt",
]
