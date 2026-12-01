"""591 網頁解析與特徵轉換（純函式，不碰資料庫）。

`scripts.sync_591` 用這裡的函式把 591 列表頁／詳情頁轉成 `lateterm` 三張表要寫的值。
測試只驗這裡，不需要網路或資料庫。
"""

from __future__ import annotations

import math
import random
import re
import time
from datetime import date, datetime, timedelta
from typing import Any, Iterable
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://rent.591.com.tw"
LIST_URL = f"{BASE_URL}/list"
REGION_TAIPEI = 1
REGION_NEW_TAIPEI = 3
REGIONS = (REGION_TAIPEI, REGION_NEW_TAIPEI)
TAIPEI_TZ = ZoneInfo("Asia/Taipei")
LISTINGS_PER_PAGE = 30
KINDS = (1, 2, 3, 4)
DELIST_AFTER = 2  # 連續幾次 404 才下架

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/152.0.0.0 Safari/537.36"
    ),
    "Referer": "https://rent.591.com.tw/",
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
}

# 591 設備標籤 → ml_listing_features 欄位。
FACILITIES = {
    "has_refrigerator": ["冰箱"],
    "has_washing_machine": ["洗衣機"],
    "has_tv": ["電視"],
    "has_air_conditioner": ["冷氣"],
    "has_water_heater": ["熱水器"],
    "has_bed": ["床"],
    "has_wardrobe": ["衣櫃"],
    "has_cable": ["第四台"],
    "has_internet": ["網路"],
    "has_gas": ["天然瓦斯"],
    "has_sofa": ["沙發"],
    "has_table": ["桌椅"],
    "has_balcony": ["陽台"],
    "has_elevator": ["電梯"],
    "has_parking": ["平面車位", "機械車位", "平面+機械車位", "其他車位"],
}


def now_taipei() -> datetime:
    return datetime.now(TAIPEI_TZ)


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    return re.sub(r"\s+", " ", value).strip() or None


def element_text(node: Any) -> str | None:
    return clean_text(node.get_text(" ", strip=True)) if node else None


def select_text(soup: BeautifulSoup, selector: str) -> str | None:
    return element_text(soup.select_one(selector))


def unique_nonempty(values: Iterable[str | None]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        value = clean_text(value)
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def create_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(HEADERS)
    return session


def request_html(
    session: requests.Session,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: float = 20,
    retries: int = 3,
) -> requests.Response:
    """GET；429 與伺服器錯誤採指數退避重試。"""
    for attempt in range(retries):
        try:
            response = session.get(url, params=params, timeout=timeout)
        except requests.RequestException:
            if attempt == retries - 1:
                raise
        else:
            if response.status_code not in {429, 500, 502, 503, 504}:
                return response
            if attempt == retries - 1:
                return response
        time.sleep((2**attempt) + random.uniform(0.2, 0.8))
    raise RuntimeError("無法取得網頁")


def decode(response: requests.Response) -> str:
    # 591 沒有穩定宣告 charset，一律當 UTF-8 解，避免 requests 猜成 ISO-8859-1。
    return response.content.decode("utf-8", errors="replace")


def parse_total(html: str) -> int:
    soup = BeautifulSoup(html, "lxml")
    node = soup.select_one("div.list-sort > p > strong") or soup.select_one(
        "main div.list-sort strong"
    )
    match = re.search(r"[\d,]+", element_text(node) or "")
    if not match:
        raise ValueError("找不到 591 搜尋結果總筆數，網頁結構可能已變更")
    return int(match.group(0).replace(",", ""))


def page_count(total: int) -> int:
    return max(1, math.ceil(total / LISTINGS_PER_PAGE))


def parse_rent(text: str | None) -> int | None:
    match = re.search(r"[\d,]+", text or "")
    return int(match.group(0).replace(",", "")) if match else None


def relative_date(text: str | None, now: datetime | None = None) -> date | None:
    if not text:
        return None
    now = now or now_taipei()
    for pattern, unit in (
        (r"(\d+)\s*分鐘(?:內|前)更新", "minutes"),
        (r"(\d+)\s*小時(?:內|前)更新", "hours"),
        (r"(\d+)\s*天前更新", "days"),
    ):
        match = re.search(pattern, text)
        if match:
            return (now - timedelta(**{unit: int(match.group(1))})).date()
    if "昨日更新" in text:
        return (now - timedelta(days=1)).date()
    return None


def parse_upload_date(text: str | None, now: datetime | None = None) -> date | None:
    if not text:
        return None
    now = now or now_taipei()
    day_match = re.search(r"(\d+)\s*天前發佈", text)
    if day_match:
        return (now - timedelta(days=int(day_match.group(1)))).date()
    date_match = re.search(r"(\d+)\s*月\s*(\d+)\s*日發佈", text)
    if date_match:
        parsed = date(now.year, int(date_match.group(1)), int(date_match.group(2)))
        return parsed.replace(year=now.year - 1) if parsed > now.date() else parsed
    if any(keyword in text for keyword in ("小時", "分鐘", "剛剛")):
        return now.date()
    return None


def parse_list_page(html: str, now: datetime | None = None) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict[str, Any]] = []
    for item in soup.select("main div.item[data-id]"):
        house_id = item.get("data-id")
        if not house_id or not str(house_id).isdigit():
            continue
        rent_node = item.select_one("strong.text-26px.font-arial div.inline-flex-row")
        if rent_node is None:
            rent_node = item.select_one("strong.text-26px.font-arial")
        update_node = item.select_one(
            "div.item-info-txt.role-name span.line:nth-child(2)"
        )
        rows.append(
            {
                "source_listing_id": int(house_id),
                "rent": parse_rent(element_text(rent_node)),
                "history_date": relative_date(element_text(update_node), now),
            }
        )
    return rows


def extract_images(soup: BeautifulSoup) -> list[str]:
    script = soup.select_one("#rent-detail-structured-data")
    if not script or not script.string:
        return []
    import json

    try:
        structured = json.loads(script.string)
    except (TypeError, ValueError):
        return []
    for item in structured.get("@graph", []) if isinstance(structured, dict) else []:
        images = item.get("image") if isinstance(item, dict) else None
        if isinstance(images, str):
            images = [images]
        if isinstance(images, list):
            return unique_nonempty(
                image
                for image in images
                if isinstance(image, str) and "(null)" not in image
            )
    return []


def extract_address(soup: BeautifulSoup) -> str | None:
    for selector in (
        'div.address span[data-gtm-behavior="address"]',
        "div.address span.load-map",
        "div.block.surround div.address p span.load-map div",
        "div.block.surround div.address",
    ):
        address = select_text(soup, selector)
        if address:
            return address
    return None


def extract_district(soup: BeautifulSoup) -> str | None:
    for breadcrumb in soup.select('section.crumbs a[href*="section="]'):
        district = element_text(breadcrumb)
        if district and district.endswith("區"):
            return district
    return None


def surrounding_texts(soup: BeautifulSoup, index: int, class_name: str) -> list[str]:
    block = soup.select_one(f"div.surround-list > div:nth-child({index})")
    if not block:
        return []
    main = block.select_one(f"div.surround-list-box.{class_name} p span")
    secondary = block.select("div.surround-list-text p span")
    return unique_nonempty([element_text(main), *(element_text(x) for x in secondary)])


def label_value(soup: BeautifulSoup, keyword: str) -> str | None:
    for item in soup.select("div.desc-item"):
        label = element_text(item.select_one("span.desc-label"))
        if label and keyword in label:
            return element_text(item.select_one("span.desc-value"))
    return None


def fee_value(soup: BeautifulSoup, keyword: str) -> str | None:
    """讀 591 費用區塊的 label/value（押金、管理費、水電費等）。"""
    for item in soup.select("div.item"):
        label = element_text(item.select_one("span.label"))
        if label == keyword:
            return element_text(item.select_one("span.value"))
    return None


def parse_detail_page(
    html: str, house_id: int, kind: int, now: datetime | None = None
) -> dict[str, Any] | None:
    """回傳清洗後的 591 欄位；頁面缺少標題與租金時視為解析失敗。"""
    now = now or now_taipei()
    soup = BeautifulSoup(html, "lxml")
    title = select_text(soup, ".title > h1")
    crumb_id = re.sub(r"\D", "", select_text(soup, "section.crumbs > span") or "")

    pattern_block = soup.select_one("div.pattern")
    pattern_values = unique_nonempty(
        element_text(span) for span in (pattern_block.select("span") if pattern_block else [])
    )
    pattern_text = next(
        (
            value
            for value in pattern_values
            if re.search(r"房|廳|衛|開放式|套房|雅房", value)
        ),
        None,
    )
    sqm_text = next((value for value in pattern_values if "坪" in value), None)
    floor_text = next(
        (value for value in pattern_values if re.search(r"(?:F|樓|整棟|頂樓|頂層)", value)),
        None,
    )

    rent = parse_rent(select_text(soup, "div.house-price span strong"))
    address = extract_address(soup) or extract_district(soup)

    facility = soup.select_one("section.block.service div.facility")
    facility_text = (
        unique_nonempty(
            element_text(node) for node in facility.select(":scope > dl:not(.del)")
        )
        if facility
        else []
    )

    value_texts = unique_nonempty(
        element_text(span) for span in soup.select("span.desc-value")
    )
    pet_text = next((value for value in value_texts if "寵物" in value), None)
    cook_text = next((value for value in value_texts if "開伙" in value), None)

    upload_text = select_text(soup, "section.contact-tip div.publish-info")

    data = {
        "source_listing_id": int(crumb_id or house_id),
        "source_url": f"{BASE_URL}/{house_id}",
        "title": title,
        "rent": rent,
        "kind": kind,
        "pattern_text": pattern_text,
        "identity_text": label_value(soup, "身份要求"),
        "sqm_text": sqm_text,
        "floor_text": floor_text,
        "full_address": address,
        "transportation_text": surrounding_texts(soup, 1, "traffic"),
        "activity_text": surrounding_texts(soup, 2, "live"),
        "education_text": surrounding_texts(soup, 3, "education"),
        "facility_text": facility_text,
        "pet_text": pet_text,
        "cook_text": cook_text,
        "rental_period": label_value(soup, "最短租期") or label_value(soup, "租期"),
        "deposit": fee_value(soup, "押金"),
        "management_fee": fee_value(soup, "管理費"),
        "water_fee": fee_value(soup, "水費"),
        "electricity_fee": fee_value(soup, "電費"),
        "rent_includes": fee_value(soup, "租金含"),
        "service_fee": fee_value(soup, "服務費"),
        "parking_fee": fee_value(soup, "車位租金"),
        "description": element_text(
            soup.select_one("section.block.house-condition div.article.t5-rich-editor")
        ),
        "upload_text": upload_text,
        "upload_date": parse_upload_date(upload_text, now),
        "crawled_time": now.replace(microsecond=0),
        "images": extract_images(soup),
    }
    if not title and rent is None:
        return None
    return data


def _number(value: str | None) -> float | None:
    match = re.search(r"-?\d+(?:\.\d+)?", (value or "").replace(",", ""))
    if not match:
        return None
    number = float(match.group(0))
    return number if math.isfinite(number) else None


def _permission(text: str | None, positive: str, negative: str) -> bool | None:
    text = text or ""
    if negative in text:
        return False
    if positive in text:
        return True
    return None


def _chinese_number(text: str) -> int | None:
    digits = {
        "零": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4,
        "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
    }
    if text == "十":
        return 10
    if text.startswith("十"):
        return 10 + digits.get(text[1], 0)
    if text.endswith("十"):
        return digits.get(text[0], 0) * 10
    if "十" in text:
        left, right = text.split("十", 1)
        return digits.get(left, 0) * 10 + (digits.get(right, 0) if right else 0)
    return digits.get(text)


def parse_rental_period(text: str | None) -> int | None:
    if not text:
        return None
    if "半年" in text:
        return 6
    for pattern, per_year in ((r"(\d+)\s*年", True), (r"(\d+)\s*個?月", False)):
        match = re.search(pattern, text)
        if match:
            return int(match.group(1)) * 12 if per_year else int(match.group(1))
    for pattern, per_year in (
        (r"([零一二兩三四五六七八九十]+)\s*年", True),
        (r"([零一二兩三四五六七八九十]+)\s*個?月", False),
    ):
        match = re.search(pattern, text)
        if match:
            value = _chinese_number(match.group(1))
            if value is not None:
                return value * 12 if per_year else value
    return None


def parse_pattern(pattern_text: str | None, kind: int | None) -> dict[str, Any]:
    text = pattern_text or ""
    if "開放式" in text:
        return {
            "layout_type": "open_plan",
            "bedrooms": None,
            "living_rooms": None,
            "bathrooms": None,
        }
    if "獨立套房" in text:
        return {"layout_type": "suite", "bedrooms": 1, "living_rooms": 0, "bathrooms": 1}
    result: dict[str, Any] = {
        "layout_type": None,
        "bedrooms": 0,
        "living_rooms": 0,
        "bathrooms": 0,
    }
    for key, unit in (("bedrooms", "房"), ("living_rooms", "廳"), ("bathrooms", "衛")):
        match = re.search(r"(\d+)\s*" + unit, text)
        if match:
            result[key] = int(match.group(1))
            result["layout_type"] = "standard"
    if result["layout_type"] is None:
        result["layout_type"] = {3: "shared_suite", 4: "shared_room"}.get(kind)
    return result


def parse_floor(floor_text: str | None) -> dict[str, Any]:
    text = re.sub(r"\s+", "", floor_text or "")
    result: dict[str, Any] = {
        "floor_type": None,
        "current_floor_start": None,
        "current_floor_end": None,
        "total_floor": None,
        "floor_ratio": 0.0,
        "is_basement": False,
        "is_rooftop_addition": False,
        "is_whole_building": False,
    }

    total_match = re.search(r"/(\d+)F$", text)
    if total_match:
        result["total_floor"] = int(total_match.group(1))

    if "頂層加蓋" in text or "頂樓加蓋" in text:
        result["floor_type"] = "rooftop_addition"
        result["is_rooftop_addition"] = True
    if "整棟" in text:
        result["floor_type"] = "whole_building"
        result["is_whole_building"] = True
        result["current_floor_start"] = 1
        result["current_floor_end"] = result["total_floor"]

    basement_range = re.search(r"^B(\d+)~(\d+)F/(\d+)F$", text)
    if basement_range:
        result["floor_type"] = "basement_range"
        result["current_floor_start"] = -int(basement_range.group(1))
        result["current_floor_end"] = int(basement_range.group(2))
        result["is_basement"] = True

    basement = re.search(r"^B(\d+)/(\d+)F$", text)
    if basement:
        result["floor_type"] = "basement"
        result["current_floor_start"] = -int(basement.group(1))
        result["current_floor_end"] = -int(basement.group(1))
        result["total_floor"] = int(basement.group(2))
        result["is_basement"] = True

    floor_range = re.search(r"^(\d+)F~(\d+)F/(\d+)F$", text)
    if floor_range:
        result["floor_type"] = "range"
        result["current_floor_start"] = int(floor_range.group(1))
        result["current_floor_end"] = int(floor_range.group(2))

    single = re.search(r"^(\d+)F/(\d+)F$", text)
    if single:
        result["floor_type"] = "single"
        result["current_floor_start"] = int(single.group(1))
        result["current_floor_end"] = int(single.group(1))
        result["total_floor"] = int(single.group(2))

    start, end = result["current_floor_start"], result["current_floor_end"]
    total = result["total_floor"]
    if (
        start is not None
        and end is not None
        and total is not None
        and total > 0
        and not result["is_basement"]
        and not result["is_whole_building"]
    ):
        result["floor_ratio"] = round((start + end) / 2 / total, 3)
    return result


def convert(cleaned: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """把清洗後的 591 資料轉成 listing / feature 兩張表的值。"""
    kind = cleaned.get("kind")
    house_id = int(cleaned["source_listing_id"])
    pattern = parse_pattern(cleaned.get("pattern_text"), kind)
    floor = parse_floor(cleaned.get("floor_text"))

    address_text = cleaned.get("full_address") or ""
    district_match = re.search(r"([^縣市]+區)", address_text)
    district = district_match.group(1) if district_match else None
    rest = address_text[district_match.end() :] if district_match else address_text
    road_match = re.search(r"([^區]+?(?:路|街|大道)(?:[一二三四五六七八九十0-9]+段)?)", rest)
    road = road_match.group(1) if road_match else None

    facility_list = cleaned.get("facility_text") or []
    facility = {
        column: bool(
            any(keyword in item for item in facility_list for keyword in keywords)
        )
        for column, keywords in FACILITIES.items()
    }

    identity_text = cleaned.get("identity_text")
    rent = cleaned.get("rent")
    area_ping = _number(cleaned.get("sqm_text"))

    listing = {
        "source": "591",
        "fk_source_listing_id": house_id,
        "source_url": cleaned["source_url"],
        "title": cleaned.get("title"),
        "rent": rent,
        "kind": kind,
        "pattern_text": cleaned.get("pattern_text"),
        "identity_text": identity_text,
        "sqm_text": cleaned.get("sqm_text"),
        "floor_text": cleaned.get("floor_text"),
        "full_address": cleaned.get("full_address"),
        "transportation_text": cleaned.get("transportation_text") or None,
        "activity_text": cleaned.get("activity_text") or None,
        "education_text": cleaned.get("education_text") or None,
        "facility_text": facility_list or None,
        "pet_text": cleaned.get("pet_text"),
        "cook_text": cleaned.get("cook_text"),
        "rental_period": cleaned.get("rental_period"),
        "deposit": cleaned.get("deposit"),
        "management_fee": cleaned.get("management_fee"),
        "water_fee": cleaned.get("water_fee"),
        "electricity_fee": cleaned.get("electricity_fee"),
        "rent_includes": cleaned.get("rent_includes"),
        "service_fee": cleaned.get("service_fee"),
        "parking_fee": cleaned.get("parking_fee"),
        "description": cleaned.get("description"),
        "upload_text": cleaned.get("upload_text"),
        "upload_date": cleaned.get("upload_date"),
        "crawled_time": cleaned.get("crawled_time"),
        "images": cleaned.get("images") or None,
    }

    feature = {
        "kind": kind,
        **pattern,
        "rent": rent,
        "area_ping": area_ping,
        "rent_per_ping": (
            rent / area_ping if rent is not None and area_ping and area_ping > 0 else None
        ),
        "allow_student": None if identity_text is None else "學生" in identity_text,
        "allow_worker": None if identity_text is None else "上班族" in identity_text,
        "allow_family": None if identity_text is None else "家庭" in identity_text,
        **floor,
        "district": district,
        "road": road,
        **facility,
        "facility_score": sum(1 for value in facility.values() if value),
        "balcony_count": _balcony_count(facility_list),
        "pet_allowed": _permission(cleaned.get("pet_text"), "可養寵物", "不可養寵物"),
        "cooking_allowed": _permission(cleaned.get("cook_text"), "可開伙", "不可開伙"),
        "rental_period_months": parse_rental_period(cleaned.get("rental_period")),
        "upload_date": cleaned.get("upload_date"),
    }
    return {"listing": listing, "feature": feature}


def _balcony_count(facility_list: list[str]) -> int:
    for item in facility_list:
        if "陽台" in item:
            match = re.search(r"(\d+)陽台", item)
            return int(match.group(1)) if match else 1
    return 0


def check_result(status_code: int) -> str:
    if status_code == 404:
        return "missing"
    if status_code == 200:
        return "alive"
    return "unknown"


def next_state(
    missing_count: int, is_active: bool, result: str
) -> tuple[int, bool, bool]:
    """回傳 (missing_count, is_active, 這一步是否要下架)。"""
    if result == "alive":
        return 0, True, False
    if result == "missing":
        count = missing_count + 1
        if count >= DELIST_AFTER:
            return count, False, True
        return count, True, False
    return missing_count, is_active, False
