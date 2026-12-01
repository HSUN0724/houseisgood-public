"""AI 租屋助手：工具呼叫、串流事件與對話管理。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from backend.config.settings import settings
from backend.integrations import gemini
from backend.models.interaction import Conversation, ConversationMessage
from backend.repositories.conversation_repository import ConversationRepository
from backend.schemas.assistant import ChatMessage, ChatRequest, MoreRequest, RelaxRequest
from backend.schemas.nimby import (
    CATEGORY_BY_LABEL,
    DEFAULT_NIMBY_RADIUS_M,
    NIMBY_CATEGORY_LABELS,
)
from backend.schemas.search import (
    DISTRICTS,
    DISTRICTS_BY_CITY,
    KIND_BY_LABEL,
    KIND_LABELS,
    MAX_RENT,
    MIN_RENT,
    SearchRequest,
)
from backend.services import assistant_prompts as prompts
from backend.services.listing_service import ListingService
from backend.services.nearby_service import PlaceNearbyService
from backend.services.nimby_service import NimbyService
from backend.services.search_service import SearchService


class AssistantError(Exception):
    """助手業務錯誤；router 依 `status_code` 轉成 HTTP 回應。"""

    status_code = 400


class ConversationNotFoundError(AssistantError):
    status_code = 404


class InvalidRequestError(AssistantError):
    status_code = 400


class AssistantUnavailableError(AssistantError):
    status_code = 503


class AssistantUpstreamError(AssistantError):
    status_code = 502


BRIEF_KEYS = (
    "id",
    "title",
    "rent",
    "rental_type",
    "district",
    "area_ping",
    "bedrooms",
    "living_rooms",
    "bathrooms",
    "furniture",
    "amenities",
    "preferred_hits",
    "preferred_total",
    "mrt_distance_m",
    "near_place_name",
    "near_place_distance_m",
    "near_place_approximate",
    "near_places",
    "updated_at",
)

# 與既有租金比較相同，少於 10 間不做高低比較。
MIN_EQUIPMENT_SAMPLE = 10
DEFAULT_ASSISTANT_RESULT_LIMIT = 6


def brief(card: dict) -> dict:
    return {key: card.get(key) for key in BRIEF_KEYS}


def criteria_from_args(
    args: dict, defaults: SearchRequest | None = None
) -> SearchRequest:
    default_result_limit = (
        defaults.page_size if defaults is not None else DEFAULT_ASSISTANT_RESULT_LIMIT
    )
    result_limit = args.get("result_limit", default_result_limit)
    if not isinstance(result_limit, int) or isinstance(result_limit, bool):
        result_limit = default_result_limit
    result_limit = min(max(result_limit, 1), DEFAULT_ASSISTANT_RESULT_LIMIT)
    furniture = []
    keywords = args.get("keywords") or []
    if isinstance(keywords, str):
        keywords = [keywords]
    keywords = keywords[:5]
    amenities = [
        {"label": item["label"], "role": item.get("role", "required")}
        for item in args.get("amenities") or []
    ]
    for item in args.get("furniture") or []:
        alias = prompts.AMENITY_ALIASES.get(item["label"])
        if alias is None:
            furniture.append(
                {"label": item["label"], "role": item.get("role", "required")}
            )
        else:
            amenities.append({"label": alias, "role": item.get("role", "required")})
    raw_districts = args.get("districts") or []
    if isinstance(raw_districts, str):
        raw_districts = [raw_districts]
    districts = [
        district
        for value in raw_districts
        for district in (
            DISTRICTS_BY_CITY.get(value)
            or ([value] if value in DISTRICTS else [])
        )
    ]
    raw_near_places = args.get("near_places") or []
    if isinstance(raw_near_places, str):
        raw_near_places = [raw_near_places]
    near_places = [
        str(value).strip() for value in raw_near_places if str(value).strip()
    ]
    updated_after = args.get("updated_after")
    updated_before = args.get("updated_before")
    updated_on = args.get("updated_on")
    if updated_on:
        try:
            updated_date = date.fromisoformat(updated_on)
        except (TypeError, ValueError) as error:
            raise ValueError("updated_on 必須是 YYYY-MM-DD") from error
        taipei = timezone(timedelta(hours=8))
        updated_after = datetime.combine(updated_date, time.min, taipei)
        updated_before = datetime.combine(updated_date, time.max, taipei)

    criterion = SearchRequest.model_validate(
        {
            "rent_min": args.get("rent_min"),
            "rent_max": args.get("rent_max"),
            "rental_types": [
                KIND_BY_LABEL[name]
                for name in args.get("rental_types") or []
                if name in KIND_BY_LABEL
            ],
            "districts": districts,
            "bedrooms": args.get("bedrooms"),
            "living_rooms": args.get("living_rooms"),
            "bathrooms": args.get("bathrooms"),
            "area_min": args.get("area_min"),
            "area_max": args.get("area_max"),
            "furniture": furniture,
            "amenities": amenities,
            "keywords": keywords,
            "near_place": args.get("near_place"),
            "near_places": near_places,
            "near_distance_m": args.get("near_distance_m") or 500,
            "near_match": args.get("near_match") or "all",
            "updated_after": updated_after,
            "updated_before": updated_before,
            "sort_by": args.get("sort_by") or (
                "updated_at_desc" if updated_on else "relevance"
            ),
            "page_size": result_limit,
        }
    )
    if defaults is None:
        return criterion

    supported = (
        "rent_min",
        "rent_max",
        "rental_types",
        "districts",
        "bedrooms",
        "living_rooms",
        "bathrooms",
        "area_min",
        "area_max",
        "keywords",
        "near_place",
        "near_places",
        "near_distance_m",
        "near_match",
        "updated_after",
        "updated_before",
        "sort_by",
    )
    updates = {
        field: getattr(criterion, field)
        for field in supported
        if field in args
    }
    if "near_place" in args and "near_places" not in args:
        updates["near_places"] = criterion.near_places
    if "near_places" in args and "near_place" not in args:
        updates["near_place"] = None
    if "updated_on" in args:
        updates.update(
            {
                "updated_after": criterion.updated_after,
                "updated_before": criterion.updated_before,
                "sort_by": criterion.sort_by,
            }
        )
    if "furniture" in args or "amenities" in args:
        updates.update(
            {
                "furniture": criterion.furniture,
                "amenities": criterion.amenities,
            }
        )
    updates.update({"page": 1, "page_size": result_limit})
    return defaults.model_copy(update=updates)


def message_json(row: ConversationMessage) -> dict:
    payload = row.payload or {}
    return {
        "id": row.id,
        "role": row.role,
        "content": row.content,
        "cards": payload.get("cards") or [],
        "comparison": payload.get("comparison"),
        "rent_comparison": payload.get("rent_comparison"),
        "relaxations": payload.get("relaxations") or [],
        "cards_total": payload.get("cards_total") or 0,
    }


class AssistantService:
    def __init__(
        self,
        conversations: ConversationRepository,
        search: SearchService,
        listings: ListingService,
        nimby: NimbyService | None = None,
        place_nearby: PlaceNearbyService | None = None,
    ) -> None:
        self.conversations = conversations
        self.search = search
        self.listings = listings
        self.nimby = nimby
        self.place_nearby = place_nearby

    # ---- Gemini ----

    def _call_gemini(
        self,
        contents: list[dict],
        context_ids: list[int],
        last_criteria: dict | None = None,
    ) -> dict:
        today = datetime.now(ZoneInfo("Asia/Taipei")).date().isoformat()
        instruction = (
            f"今天是 {today}（台灣時間）。\n"
            + prompts.SYSTEM_INSTRUCTION
            + self._criteria_note(last_criteria)
        )
        if context_ids:
            instruction += (
                "\n上一輪顯示的房屋 id 為："
                + "、".join(str(listing_id) for listing_id in context_ids)
                + "。若租客說「前幾間」「這幾間」，直接拿這些 id 呼叫 compare_listings；"
                "問設備時呼叫 listing_facilities；問附近嫌惡設施時呼叫 nearby_nimby，"
                "問附近店家或地標時呼叫 nearby_places（可帶房源 id 或行政區）。"
            )
        try:
            return gemini.generate(
                api_key=settings.gemini_api_key.get_secret_value(),
                model=settings.gemini_model,
                system_instruction=instruction,
                contents=contents,
                tools=prompts.TOOL_DECLS,
            )
        except gemini.GeminiUnavailableError as error:
            raise AssistantUnavailableError("AI 助手目前無法使用") from error
        except gemini.GeminiResponseError as error:
            raise AssistantUpstreamError(str(error)) from error

    # ---- 工具 ----

    def _run_tool(
        self,
        name: str,
        args: dict,
        default_criteria: SearchRequest | None = None,
    ) -> tuple[dict, dict]:
        if name == "search_listings":
            criterion = criteria_from_args(args, default_criteria)
            result = self.search.search(criterion)
            return (
                {
                    "total": result["total"],
                    "items": [brief(card) for card in result["items"]],
                    "relaxations": [
                        step["description"] for step in result["relaxations"]
                    ],
                    "near_place": result.get("near_place"),
                    "near_places": result.get("near_places"),
                    "near_match": result.get("near_match"),
                },
                {
                    "cards": result["items"],
                    "relaxations": result["relaxations"],
                    "criteria": criterion.model_dump(
                        mode="json", exclude={"page"}
                    ),
                    "total": result["total"],
                },
            )

        if name == "relax_search":
            criterion = criteria_from_args(args, default_criteria)
            steps = self.search.relaxations(criterion)
            chosen = next(
                (step for step in steps if step["kind"] == args.get("kind")), None
            )
            if chosen is None:
                return (
                    {
                        "applied": None,
                        "options": [s["description"] for s in steps],
                    },
                    {},
                )
            relaxed = SearchRequest.model_validate(chosen["criteria"])
            result = self.search.search(relaxed)
            return (
                {
                    "applied": chosen["description"],
                    "total": result["total"],
                    "items": [brief(card) for card in result["items"]],
                    "near_place": result.get("near_place"),
                    "near_places": result.get("near_places"),
                    "near_match": result.get("near_match"),
                },
                {
                    "cards": result["items"],
                    "relaxations": result["relaxations"],
                    "criteria": relaxed.model_dump(
                        mode="json", exclude={"page"}
                    ),
                    "total": result["total"],
                },
            )

        if name == "rent_median":
            criterion = criteria_from_args(args)
            scope = (
                "資料來源：現有 591 刊登資料；僅統計仍在刊登、具有行政區資料，"
                f"且月租金介於 {MIN_RENT:,}–{MAX_RENT:,} 元的房源。"
                "以每筆刊登的月租金計算中位數，四捨五入至元；非每坪租金或實際成交租金。"
            )
            if args.get("equipment") is not None:
                equipment = args["equipment"]
                if equipment not in prompts.EQUIPMENT_LABELS:
                    raise InvalidRequestError("不支援的設備類別")
                if args.get("group_by_district") is True or args.get("group_by_rental_type") is True:
                    raise InvalidRequestError("設備分析不可同時使用行政區或房型分組")
                criterion = criterion.model_copy(update={"districts": criterion.districts or list(DISTRICTS)})
                kinds = list(dict.fromkeys(criterion.rental_types or KIND_LABELS))
                evidence_source = "591 刊登設備資訊"
                if equipment not in prompts.LISTING_ONLY_EQUIPMENT:
                    evidence_source += f"或 YOLO 影像辨識（信心分數至少 {settings.detection_min_confidence:g}）"
                items = []
                for kind in kinds:
                    stats = self.search.equipment_rent_stats(
                        criterion.model_copy(update={"rental_types": [kind]}),
                        equipment, prompts.AMENITY_ALIASES.get(equipment),
                        use_yolo=equipment not in prompts.LISTING_ONLY_EQUIPMENT,
                    )
                    items.extend({**item, "rental_type": KIND_LABELS[kind]} for item in stats["items"])
                payload = {
                    "group_by": "equipment",
                    "equipment": equipment,
                    "equipment_label": prompts.EQUIPMENT_LABELS[equipment],
                    "districts": criterion.districts,
                    "all_districts": len(DISTRICTS),
                    "rental_types": [KIND_LABELS[kind] for kind in kinds],
                    "area_min": criterion.area_min,
                    "area_max": criterion.area_max,
                    "items": items,
                    "min_sample_count": MIN_EQUIPMENT_SAMPLE,
                    "scope": (
                        scope + f" 設備證據來源：{evidence_source}；以房源 ID 去重。"
                        f"坪數篩選：{criterion.area_min if criterion.area_min is not None else '不限'} 至 "
                        f"{criterion.area_max if criterion.area_max is not None else '不限'} 坪。"
                        "P25/P75 使用線性插值，統計值四捨五入至元。"
                    ),
                    "note": (
                        "未確認有設備不代表實際沒有；坪數、屋齡等因素也會影響租金，不能認定設備造成租金變動。"
                    ),
                }
                return payload, {"rent_comparison": payload}
            if args.get("group_by_rental_type") is True:
                if args.get("group_by_district") is True:
                    raise InvalidRequestError("請選擇按行政區或按房型分組，不可同時使用")
                kinds = list(dict.fromkeys(criterion.rental_types or KIND_LABELS))
                payload = {
                    "group_by": "rental_type",
                    "districts": criterion.districts or list(DISTRICTS),
                    "all_districts": len(DISTRICTS),
                    "rental_types": [KIND_LABELS[kind] for kind in kinds],
                    "items": [
                        {
                            "rental_type": KIND_LABELS[kind],
                            **self.search.rent_median(criterion.model_copy(update={
                                "districts": criterion.districts or list(DISTRICTS),
                                "rental_types": [kind],
                            })),
                        }
                        for kind in kinds
                    ],
                    "scope": scope,
                    "note": "各房型分開統計；整層住家為整戶租金，套房與雅房通常為單間租金，空間與租用單位不同。",
                }
                return payload, {"rent_comparison": payload}
            if args.get("group_by_district") is True:
                note = ""
                if not criterion.rental_types:
                    note = prompts.OVERALL_MEDIAN_NOTE
                elif len(criterion.rental_types) > 1:
                    note = "此中位數合併所選房型；各區房型組成不同可能造成比較偏差，建議指定單一房型再比較。"
                payload = {
                    "items": [
                        {
                            "district": district,
                            **self.search.rent_median(
                                criterion.model_copy(update={"districts": [district]})
                            ),
                        }
                        for district in dict.fromkeys(criterion.districts or DISTRICTS)
                    ],
                    "rental_types": [KIND_LABELS[kind] for kind in criterion.rental_types]
                    or list(KIND_LABELS.values()),
                    "scope": scope,
                    "note": note,
                }
                return payload, {"rent_comparison": payload}
            payload = {
                "districts": criterion.districts or ["全雙北"],
                "rental_types": [
                    KIND_LABELS[kind] for kind in criterion.rental_types
                ]
                or list(KIND_LABELS.values()),
                **self.search.rent_median(criterion),
            }
            if not criterion.rental_types:
                payload["note"] = prompts.OVERALL_MEDIAN_NOTE
            return payload, {}

        if name == "listing_facilities":
            listing_ids = [int(item) for item in args.get("listing_ids") or []]
            if not 1 <= len(listing_ids) <= 4:
                raise InvalidRequestError("設備查詢需要 1 至 4 間房屋")
            return {"items": self.listings.amenities(listing_ids)}, {}

        if name == "compare_listings":
            items = self.listings.compare(
                [int(item) for item in args.get("listing_ids") or []]
            )
            return (
                {"items": [brief(card) for card in items]},
                {"comparison": items},
            )

        if name == "nearby_nimby":
            if self.nimby is None:
                raise AssistantUnavailableError("AI 助手目前無法查詢嫌惡設施")
            raw_listing_ids = args.get("listing_ids") or []
            if isinstance(raw_listing_ids, (int, str)):
                raw_listing_ids = [raw_listing_ids]
            listing_ids = [int(item) for item in raw_listing_ids]
            raw_districts = args.get("districts") or []
            if isinstance(raw_districts, str):
                raw_districts = [raw_districts]
            districts = [
                district
                for value in raw_districts
                for district in (
                    DISTRICTS_BY_CITY.get(value)
                    or ([value] if value in DISTRICTS else [])
                )
            ]
            if not listing_ids and not districts:
                raise InvalidRequestError("請提供房源 id 或行政區")
            if len(listing_ids) > 4:
                raise InvalidRequestError("嫌惡設施查詢最多 4 間房屋")
            radius_m = int(args.get("radius_m") or DEFAULT_NIMBY_RADIUS_M)
            if not 100 <= radius_m <= 3000:
                raise InvalidRequestError("距離需介於 100 到 3000 公尺")
            categories = []
            for value in args.get("categories") or []:
                key = CATEGORY_BY_LABEL.get(value, value)
                if key not in NIMBY_CATEGORY_LABELS:
                    raise InvalidRequestError("不支援的嫌惡設施類別")
                categories.append(key)
            return (
                self.nimby.query(
                    listing_ids=listing_ids,
                    districts=districts,
                    radius_m=radius_m,
                    categories=categories or None,
                ),
                {},
            )

        if name == "nearby_places":
            if self.place_nearby is None:
                raise AssistantUnavailableError("AI 助手目前無法查詢附近的店家")
            raw_listing_ids = args.get("listing_ids") or []
            if isinstance(raw_listing_ids, (int, str)):
                raw_listing_ids = [raw_listing_ids]
            listing_ids = [int(item) for item in raw_listing_ids]
            if len(listing_ids) > 4:
                raise InvalidRequestError("店家查詢最多 4 間房屋")
            raw_districts = args.get("districts") or []
            if isinstance(raw_districts, str):
                raw_districts = [raw_districts]
            districts = [
                district
                for value in raw_districts
                for district in (
                    DISTRICTS_BY_CITY.get(value)
                    or ([value] if value in DISTRICTS else [])
                )
            ]
            if not listing_ids and not districts:
                raise InvalidRequestError("請提供房源 id 或行政區")
            raw_places = args.get("places") or []
            if isinstance(raw_places, str):
                raw_places = [raw_places]
            places = [
                str(value).strip() for value in raw_places if str(value).strip()
            ]
            if not 1 <= len(places) <= 5:
                raise InvalidRequestError("店家查詢需要 1 至 5 個關鍵字")
            radius_m = int(args.get("radius_m") or DEFAULT_NIMBY_RADIUS_M)
            if not 100 <= radius_m <= 3000:
                raise InvalidRequestError("距離需介於 100 到 3000 公尺")
            return (
                self.place_nearby.query(
                    listing_ids=listing_ids,
                    districts=districts,
                    places=places,
                    radius_m=radius_m,
                ),
                {},
            )

        raise InvalidRequestError(f"未知工具：{name}")

    # ---- 提示輔助 ----

    @staticmethod
    def _tool_status(name: str, args: dict) -> tuple[str, str]:
        raw_near = args.get("near_places") or args.get("near_place") or []
        if isinstance(raw_near, str):
            raw_near = [raw_near]
        near_label = "、".join(
            str(item).strip() for item in raw_near if str(item).strip()
        )
        if near_label and name in {"search_listings", "relax_search"}:
            return "nearby", f"正在尋找靠近「{near_label}」的房源…"
        if name == "nearby_nimby":
            return "nimby", prompts.TOOL_STEPS["nearby_nimby"]
        if name == "nearby_places":
            return "places", prompts.TOOL_STEPS["nearby_places"]
        raw = args.get("keywords") or []
        if isinstance(raw, str):
            raw = [raw]
        keywords = [str(item).strip() for item in raw if str(item).strip()]
        if name == "relax_search" and args.get("kind") == "keyword":
            return "relax_search", "正在移除關鍵字限制並重新搜尋…"
        if keywords and name in {"search_listings", "relax_search"}:
            shown = "、".join(keywords[:3])
            more = "等" if len(keywords) > 3 else ""
            return "keyword_search", f"正在搜尋標題與描述中的關鍵字「{shown}{more}」…"
        return name or "tool", prompts.TOOL_STEPS.get(name, "正在查詢資料…")

    @staticmethod
    def _criteria_note(criteria: dict | None) -> str:
        if not criteria:
            return ""
        brief_values = {
            key: value
            for key, value in criteria.items()
            if key not in {"page", "page_size"} and value not in (None, [], {})
        }
        if not brief_values:
            return ""
        return (
            "\n目前可沿用的搜尋條件，來源可能是網頁篩選或上一輪對話（JSON）："
            + json.dumps(brief_values, ensure_ascii=False)
            + "。租客說「改成…」時只取代對應欄位，其餘沿用。"
            "這些條件已由系統提供，不得聲稱無法讀取網頁篩選；"
            "租客要求依目前條件推薦時，直接呼叫 search_listings。"
            "除非租客明確更改，否則呼叫 search_listings 時必須原樣帶上目前的 districts、"
            "rental_types、area_min、area_max、furniture、amenities、keywords、"
            "near_places、near_match、near_distance_m 與租金上下限，一項都不能省略。"
            "租客增加地標時，把目前 near_places 與新地標一起帶上；改成另一個地標時才替換。"
            "租客問附近嫌惡設施時，帶目前 districts 或對話中的房源 id 呼叫 nearby_nimby。"
            "問附近店家或地標時，帶目前 districts 或對話中的房源 id 呼叫 nearby_places。"
        )

    # ---- 產生回覆 ----

    def _respond_events(
        self,
        history: list[ChatMessage],
        context_ids: list[int],
        last_user: str,
        selected_ids: list[int] | None = None,
        last_criteria: dict | None = None,
        last_equipment: str | None = None,
        default_criteria: SearchRequest | None = None,
    ) -> Iterator[dict]:
        if not selected_ids and prompts.is_greeting(last_user):
            return {
                "reply": prompts.GREETING_REPLY,
                "cards": [],
                "comparison": None,
                "relaxations": [],
                "criteria": None,
                "total": 0,
            }

        if not selected_ids and prompts.room_scoped_object(last_user):
            return {
                "reply": prompts.ROOM_SCOPED_REPLY,
                "cards": [],
                "comparison": None,
                "relaxations": [],
                "criteria": None,
                "total": 0,
            }

        if not selected_ids and (amount := prompts.ambiguous_rent(last_user)):
            return {
                "reply": f"請問租金「{amount}」是指{amount}以上，還是{amount}以下？我確認後再幫你找。",
                "cards": [],
                "comparison": None,
                "relaxations": [],
                "criteria": None,
                "total": 0,
            }

        # 還沒有任何房源時要求比較「前幾間」，說明原因而不是落成制式拒絕。
        if (
            not selected_ids
            and not context_ids
            and prompts.compare_reference(last_user)
        ):
            return {
                "reply": prompts.COMPARE_EMPTY_REPLY,
                "cards": [],
                "comparison": None,
                "relaxations": [],
                "criteria": None,
                "total": 0,
            }

        contents = [
            {
                "role": "model" if message.role == "assistant" else "user",
                "parts": [{"text": message.content}],
            }
            for message in history
        ]
        selected_items: list[dict] | None = None
        model_text = last_user
        if selected_ids:
            try:
                selected_items = self.listings.compare(selected_ids)
            except ValueError as error:
                raise InvalidRequestError(str(error)) from error
            model_text += (
                "\n\n（租客已在介面勾選房屋 id："
                + "、".join(str(listing_id) for listing_id in selected_ids)
                + "。要比較時直接呼叫 compare_listings；問附近嫌惡設施時呼叫 nearby_nimby，"
                "問附近店家或地標時呼叫 nearby_places，不要重新搜尋。）"
            )
        contents.append({"role": "user", "parts": [{"text": model_text}]})

        tool_called = False
        cards: list[dict] = []
        comparison: list[dict] | None = None
        rent_comparison: dict | None = None
        relaxations: list[dict] = []
        criteria: dict | None = None
        total = 0
        reply = ""
        corrected_date_search = False
        requested_result_limit = prompts.requested_listing_count(last_user)

        yield {
            "type": "status",
            "step": "understanding",
            "label": "正在理解你的問題…",
        }

        for _ in range(4):
            data = self._call_gemini(contents, context_ids, last_criteria)
            candidates = data.get("candidates") or []
            if not candidates:
                raise AssistantUpstreamError("LLM 沒有回覆")
            parts = candidates[0].get("content", {}).get("parts", [])

            calls = [part["functionCall"] for part in parts if "functionCall" in part]
            texts = [part.get("text", "") for part in parts if part.get("text")]
            if not calls:
                if (
                    not tool_called
                    and not corrected_date_search
                    and prompts.updated_date_query(last_user)
                ):
                    corrected_date_search = True
                    contents.append({"role": "model", "parts": parts})
                    contents.append(
                        {
                            "role": "user",
                            "parts": [
                                {
                                    "text": (
                                        "這項指定日期搜尋已支援。不得回覆沒有日期篩選欄位；"
                                        "請立即呼叫 search_listings，將日期用 updated_on 傳入。"
                                    )
                                }
                            ],
                        }
                    )
                    continue
                reply = "".join(texts).strip()
                break

            tool_called = True
            contents.append({"role": "model", "parts": parts})
            responses = []
            for call in calls:
                name = call.get("name", "")
                args = call.get("args") or {}
                # 房源卡片數量必須和租客本輪指定的筆數一致。這裡由後端
                # 再覆寫一次，避免模型文字理解正確，工具卻仍使用預設 6 筆。
                if requested_result_limit is not None and name in {
                    "search_listings",
                    "relax_search",
                }:
                    args = {**args, "result_limit": requested_result_limit}
                step, label = self._tool_status(name, args)
                yield {"type": "status", "step": step, "label": label}
                try:
                    if name == "search_listings" and prompts.equipment_query_only(last_user):
                        amenities = {key for key, label in prompts.AMENITIES.items() if label in last_user}
                        furniture = {key for key, label in prompts.FURNITURE.items() if label in last_user}
                        mentioned = prompts.equipment_keys(last_user)
                        amenities.update(prompts.AMENITY_ALIASES[key] for key in mentioned if key in prompts.AMENITY_ALIASES)
                        furniture.update(key for key in mentioned if key in prompts.FURNITURE)
                        if amenities or furniture:
                            requested = criteria_from_args(args)
                            if (
                                {item.label for item in requested.amenities} != amenities
                                or {item.label for item in requested.furniture} != furniture
                                or any(item.role != "required" for item in [*requested.amenities, *requested.furniture])
                            ):
                                raise InvalidRequestError("請只搜尋本輪明確詢問的設備，設為 required，不可沿用上一輪設備條件")
                    if name == "rent_median":
                        if prompts.equipment_query_only(last_user):
                            raise InvalidRequestError("本輪只詢問設備有無，請用 search_listings 查詢當前指定設備，不要做租金統計")
                        explicit = prompts.equipment_keys(last_user)
                        if args.get("equipment") or explicit:
                            if len(explicit) == 1:
                                # 本輪明確名稱優先，模型傳錯設備時直接校正，不再猜測。
                                args = {**args, "equipment": explicit[0]}
                            elif not explicit and last_equipment and prompts.equipment_scope_followup(last_user):
                                args = {**args, "equipment": last_equipment}
                            elif not explicit:
                                raise InvalidRequestError(
                                    "這項設備尚未支援租金分析。請依不支援設備的回覆格式，"
                                    "帶入使用者本輪實際詢問的設備名稱，不提資料來源，只提供電梯這一個替代問題。"
                                )
                            elif args.get("equipment") not in explicit:
                                raise InvalidRequestError("請查詢本輪明確指定的設備，不可替換成其他設備")
                    result, extras = self._run_tool(name, args, default_criteria)
                except (InvalidRequestError, ValueError) as error:
                    result, extras = {"error": str(error)}, {}
                response = {"name": call.get("name"), "response": result}
                if call.get("id"):
                    response["id"] = call["id"]
                responses.append({"functionResponse": response})
                cards = extras.get("cards", cards)
                comparison = extras.get("comparison", comparison)
                rent_comparison = extras.get("rent_comparison", rent_comparison)
                relaxations = extras.get("relaxations", relaxations)
                criteria = extras.get("criteria", criteria)
                total = extras.get("total", total)
            contents.append({"role": "user", "parts": responses})

            yield {
                "type": "status",
                "step": "composing",
                "label": "正在整理回覆…",
            }
            if rent_comparison is not None:
                if rent_comparison.get("group_by") == "equipment":
                    districts = rent_comparison["districts"]
                    rental_types = rent_comparison["rental_types"]
                    location = "全雙北" if len(districts) == len(DISTRICTS) else "、".join(districts)
                    lines = [f"{location}的{rent_comparison['equipment_label']}租金比較，依房型分開統計："]
                    for kind in rental_types:
                        pair = [item for item in rent_comparison["items"] if item["rental_type"] == kind]
                        if any(item["count"] == 0 for item in pair):
                            lines.append(f"{kind}：其中一組查無資料，暫時無法比較。")
                        elif any(item["count"] < MIN_EQUIPMENT_SAMPLE for item in pair):
                            lines.append(f"{kind}：樣本不足，暫時無法比較（每組至少 {MIN_EQUIPMENT_SAMPLE} 間）。")
                        else:
                            difference = pair[0]["median"] - pair[1]["median"]
                            relation = "較高" if difference > 0 else "較低" if difference < 0 else "相同"
                            lines.append(f"{kind}：確認有設備這組的租金中位數{relation}。")
                    reply = "\n".join(lines) + "\n" + rent_comparison["note"]
                    break
                # 統計已完成，直接用真實數值產生摘要，避免第二次模型呼叫
                # 超時或重複查詢時，把已成功取得的圖表一併丟失。
                items = sorted(
                    (item for item in rent_comparison["items"]
                     if item["median"] is not None and item["count"] > 0),
                    key=lambda item: item["median"],
                )
                if not items:
                    reply = "目前查無符合統計範圍的租金資料。"
                else:
                    label = "rental_type" if rent_comparison.get("group_by") == "rental_type" else "district"
                    low, high = items[0], items[-1]
                    reply = (
                        f"本次統計中，{low[label]}的月租金中位數最低，為 {low['median']:,} 元"
                        f"（有效樣本 {low['count']:,} 筆）。"
                    )
                    if len(items) > 1:
                        reply += (
                            f"{high[label]}為 {high['median']:,} 元（有效樣本 {high['count']:,} 筆），"
                            f"最高與最低相差 {high['median'] - low['median']:,} 元。"
                        )
                if rent_comparison["note"]:
                    reply += "\n" + rent_comparison["note"]
                break
        else:
            reply = "我需要再確認一次你的需求，請換個方式描述。"

        if comparison is None and selected_items is not None:
            comparison = selected_items

        if not tool_called and not prompts.rental_related(last_user):
            reply = prompts.REFUSAL

        return {
            "reply": reply or "我已為你查詢，請看下方結果。",
            "cards": cards,
            "comparison": comparison,
            "rent_comparison": rent_comparison,
            "relaxations": relaxations if not cards else [],
            "criteria": criteria,
            "total": total,
        }

    # ---- 對話 ----

    def _conversation(self, conversation_id: int, user_id: int) -> Conversation:
        conversation = self.conversations.get(conversation_id)
        if conversation is None or conversation.user_id != user_id:
            raise ConversationNotFoundError("找不到對話")
        return conversation

    def chat_events(self, request: ChatRequest, user_id: int) -> Iterator[dict]:
        if request.conversation_id is None:
            conversation = self.conversations.create(
                user_id, prompts.title(request.message)
            )
            rows: list[ConversationMessage] = []
        else:
            conversation = self._conversation(request.conversation_id, user_id)
            rows = self.conversations.recent_messages(conversation.id, limit=20)

        last_criteria = next(
            (
                (row.payload or {}).get("criteria")
                for row in reversed(rows)
                if row.role == "assistant" and (row.payload or {}).get("criteria")
            ),
            None,
        )
        history = []
        last_equipment = None
        for row in rows:
            content = row.content
            chart = (row.payload or {}).get("rent_comparison")
            if row.role == "assistant":
                last_equipment = chart.get("equipment") if chart and chart.get("group_by") == "equipment" else None
            if row.role == "assistant" and chart:
                # 沿用訊息既有 payload，讓簡短追問仍能取得上一輪的統計條件。
                context = {
                    "group_by": chart.get("group_by", "district"),
                    "districts": chart.get("districts") or [
                        item["district"] for item in chart["items"] if "district" in item
                    ],
                    "rental_types": chart["rental_types"],
                }
                if chart.get("group_by") == "equipment":
                    context.update({key: chart.get(key) for key in ("equipment", "area_min", "area_max")})
                content += "\n本輪租金比較條件：" + json.dumps(context, ensure_ascii=False)
            history.append(ChatMessage(role=row.role, content=content))
        page_criteria = (
            request.criteria.model_dump(mode="json")
            if request.criteria
            else None
        )
        result = yield from self._respond_events(
            history,
            list(conversation.context_ids or []),
            request.message,
            selected_ids=request.listing_ids,
            last_criteria=page_criteria or last_criteria,
            last_equipment=last_equipment,
            default_criteria=request.criteria,
        )

        if result["cards"]:
            self.conversations.save_context(
                conversation, [card["id"] for card in result["cards"]]
            )
        elif request.listing_ids:
            self.conversations.save_context(
                conversation, list(request.listing_ids)
            )

        messages = self.conversations.append(
            conversation,
            request.message,
            result["reply"],
            {
                "cards": result["cards"],
                "comparison": result["comparison"],
                "rent_comparison": result.get("rent_comparison"),
                "relaxations": result["relaxations"],
                "criteria": result["criteria"],
                "cards_total": result.get("total") or 0,
            },
        )
        yield {
            "type": "result",
            "conversation_id": conversation.id,
            "title": conversation.title,
            "messages": [message_json(row) for row in messages],
        }

    def relax(self, request: RelaxRequest, user_id: int) -> dict:
        conversation = self._conversation(request.conversation_id, user_id)
        rows = self.conversations.recent_messages(conversation.id, limit=20)
        step = next(
            (
                candidate
                for row in reversed(rows)
                if row.role == "assistant"
                for candidate in (row.payload or {}).get("relaxations") or []
                if candidate.get("kind") == request.kind
            ),
            None,
        )
        if step is None:
            raise ConversationNotFoundError("找不到可套用的放寬建議")

        result = self.search.search(SearchRequest.model_validate(step["criteria"]))
        cards = result["items"]
        if cards:
            self.conversations.save_context(
                conversation, [card["id"] for card in cards]
            )
        messages = self.conversations.append(
            conversation,
            f"同意放寬：{step['description']}",
            f"已套用放寬：{step['description']}，共 {result['total']} 筆。",
            {
                "cards": cards,
                "comparison": None,
                "relaxations": result["relaxations"] if not cards else [],
                "criteria": step["criteria"],
                "cards_total": result["total"],
            },
        )
        return {
            "conversation_id": conversation.id,
            "title": conversation.title,
            "messages": [message_json(row) for row in messages],
        }

    def more_cards(self, request: MoreRequest, user_id: int) -> dict:
        conversation = self._conversation(request.conversation_id, user_id)
        message = self.conversations.get_message(request.message_id)
        if message is None or message.conversation_id != conversation.id:
            raise ConversationNotFoundError("找不到這則回覆")
        criteria = (message.payload or {}).get("criteria")
        if message.role != "assistant" or not criteria:
            raise InvalidRequestError("這則回覆沒有可延伸的搜尋結果")
        # 用訊息存下的條件重跑同一組搜尋，只換頁碼。
        saved_criterion = SearchRequest.model_validate(criteria)
        page_size = min(
            saved_criterion.page_size, DEFAULT_ASSISTANT_RESULT_LIMIT
        )
        criterion = saved_criterion.model_copy(
            update={"page": request.page, "page_size": page_size}
        )
        result = self.search.search(criterion)
        return {
            "items": result["items"],
            "total": result["total"],
            "page": request.page,
            "page_size": page_size,
        }

    def list_conversations(self, user_id: int) -> dict:
        rows = self.conversations.list_for_user(user_id)
        return {
            "items": [
                {"id": row.id, "title": row.title, "updated_at": row.updated_at}
                for row in rows
            ]
        }

    def get_conversation(self, conversation_id: int, user_id: int) -> dict:
        conversation = self._conversation(conversation_id, user_id)
        rows = self.conversations.messages(conversation.id)
        return {
            "id": conversation.id,
            "title": conversation.title,
            "messages": [message_json(row) for row in rows],
        }

    def delete_conversation(self, conversation_id: int, user_id: int) -> dict:
        conversation = self._conversation(conversation_id, user_id)
        self.conversations.delete(conversation)
        return {"ok": True}
