"""API 契約測試用的假 service 與範例資料（不需資料庫）。"""

from __future__ import annotations

from datetime import datetime, timezone


class FakeUser:
    def __init__(self, user_id: int = 1) -> None:
        self.user_id = user_id
        self.nickname = "測試會員"
        self.email = "test@example.com"


def sample_card(listing_id: int = 7) -> dict:
    return {
        "id": listing_id,
        "title": "測試房源",
        "rent": 18000,
        "kind": 2,
        "rental_type": "獨立套房",
        "district": "大安區",
        "area_ping": 12.5,
        "bedrooms": 1,
        "living_rooms": 0,
        "bathrooms": 1,
        "floor": 3,
        "total_floor": 10,
        "mrt_distance_m": 320,
        "bus_distance_m": 120,
        "image_url": "http://example.test/1.jpg",
        "image_count": 8,
        "source_url": "https://rent.591.com.tw/1",
        "furniture": ["bathtub"],
        "amenities": ["冰箱"],
        "preferred_hits": 1,
        "preferred_total": 2,
        "preferred_matched": ["bathtub"],
        "inferred": True,
        "renovation": {"tier": "standard", "label": "中等裝潢", "confidence": 0.62},
        "delisted": False,
    }


def sample_rank() -> dict:
    return {
        "final_score": 78.5,
        "basic_score": 30.0,
        "priority_score": 48.5,
        "basic": {
            "score": 30.0,
            "raw_score": 30.0,
            "max_score": 40,
            "selected_weight": 10.0,
            "matched_weight": 7.5,
            "coverage": 0.75,
            "items": [
                {
                    "key": "has_tv",
                    "label": "電視",
                    "role": "preferred",
                    "weight": 6.0,
                    "status": "matched",
                    "evidence": "591 標示",
                }
            ],
        },
        "priority": {
            "score": 48.5,
            "raw_score": 48.5,
            "max_score": 60,
            "coverage": 0.8,
            "unknown_keys": [],
            "na_keys": [],
            "items": [
                {
                    "rank": 1,
                    "key": "elevator",
                    "label": "有電梯",
                    "weight": 1.0,
                    "max_score": 60.0,
                    "condition_score": 48.5,
                    "requirement_fit": 1.0,
                    "relative_advantage": None,
                    "status": "matched",
                    "value": True,
                    "threshold": None,
                    "median": None,
                    "place_name": None,
                    "evidence": ["591 標示有電梯"],
                }
            ],
        },
        "unknown": [],
        "coverage": 0.8,
        "reliable": True,
    }


def sample_marker(listing_id: int = 7) -> dict:
    return {
        "id": listing_id,
        "latitude": 25.033,
        "longitude": 121.543,
        "rent": 18000,
        "district": "大安區",
        "area_ping": 12.5,
        "rental_type": "獨立套房",
        "image_url": "http://example.test/1.jpg",
        "amenities": ["冰箱", "冷氣"],
        "approximate": False,
    }


def sample_detail(listing_id: int = 7) -> dict:
    card = sample_card(listing_id)
    return {
        **card,
        "description": "採光良好",
        "full_address": "台北市大安區測試路 1 號",
        "latitude": 25.03,
        "longitude": 121.54,
        "approximate": False,
        "upload_date": "2026-10-20",
        "rental_period": "一年",
        "deposit": "兩個月",
        "management_fee": "500",
        "water_fee": "台水",
        "electricity_fee": "台電",
        "rent_includes": "網路",
        "service_fee": None,
        "parking_fee": None,
        "mrt_station": {"station_key": "BR01", "name": "大安", "distance_m": 320},
        "bus_stop": {"stop_uid": "U1", "name": "大安站", "distance_m": 120},
        "radar": {
            "cohort": {"label": "大安區・獨立套房", "sample_size": 42, "fallback": False},
            "axes": [
                {
                    "key": "rent",
                    "label": "租金",
                    "value": 12.5,
                    "score": 70,
                    "better": "lower",
                }
            ],
        },
        "images": [{"position": 1, "url": "http://example.test/1.jpg"}],
        "furniture_present": {"bathtub": True},
        "furniture_evidence": {"bathtub": [{"position": 1, "confidence": 0.8}]},
        "inference": {
            "model": "yolo26m",
            "inferred_at": "2026-10-20T10:00:00+00:00",
            "image_count": 8,
        },
    }


def sample_personal_item(listing_id: int = 7) -> dict:
    return {
        **sample_card(listing_id),
        "scores": {
            "traffic": 70,
            "equipment": 60,
            "space": 55,
            "rent_burden": 80,
        },
        "quality": {"score": 58, "parts": {"space": 55, "equipment": 60}},
        "cohort": {"label": "大安區・獨立套房", "sample_size": 42, "fallback": False},
        "hard": {
            "status": "pass",
            "checks": [
                {
                    "key": "rent",
                    "label": "租金上限 20,000",
                    "status": "pass",
                    "evidence": "18,000 元",
                    "source": "591 刊登",
                }
            ],
        },
        "rent_context": {"per_ping": 1440, "cohort_percentile": 70},
        "confirm": ["家具尚未完成影像推論"],
    }


class FakeSearchService:
    def __init__(self) -> None:
        self.calls = 0

    def search(self, criterion):
        self.calls += 1
        return {
            "items": [sample_card(), sample_card(8)],
            "total": 2,
            "page": criterion.page,
            "page_size": criterion.page_size,
            "relaxations": [
                {
                    "kind": "rent",
                    "description": "租金上限提高到 12,000 元",
                    "criteria": {"rent_max": 12000},
                }
            ],
        }

    def ranked(self, criterion, preferences):
        return {
            "items": [{**sample_card(), "rank": sample_rank()}],
            "total": 1,
            "page": criterion.page,
            "page_size": criterion.page_size,
            "relaxations": [],
            "rank_meta": {
                "enabled": True,
                "total": 1,
                "candidate_total": 1,
                "medians": {"bedrooms": 1.0},
                "advantage_ranges": {"bedrooms": 2.0},
                "unknown_total": 0,
            },
        }

    def rent_median(self, criterion):
        return {"median": 15000, "count": 120}

    def map_markers(self, criterion):
        return {
            "markers": [sample_marker(), sample_marker(8)],
            "truncated": criterion.bounds is not None,
        }

    def relaxations(self, criterion):
        return []


class FakeListingService:
    def detail(self, listing_id: int):
        return sample_detail(listing_id) if listing_id == 7 else None

    def compare(self, listing_ids):
        return [sample_card(listing_id) for listing_id in listing_ids]

    def personal_compare(self, listing_ids, criterion=None):
        return {
            "items": [sample_personal_item(listing_id) for listing_id in listing_ids],
            "common_dimensions": ["traffic", "equipment"],
            "excluded_dimensions": [],
            "rent_summary": {
                "min": 18000,
                "median": 18000,
                "max": 18000,
                "mixed_types": False,
            },
            "applied_criteria": None,
            "rankable": True,
        }

    def amenities(self, listing_ids):
        return [{"id": listing_id, "amenities": []} for listing_id in listing_ids]

    def cards_for(self, listing_ids, include_radar=False, include_delisted=False):
        return [sample_card(listing_id) for listing_id in listing_ids]

    def card(self, listing, feature, present, criterion, transit=None, renovation=None):
        return sample_card(listing.id)


class FakeFavoriteService:
    def list(self, user_id: int) -> dict:
        return {"items": [sample_card()]}

    def add(self, user_id: int, listing_id: int) -> None:
        return None

    def remove(self, user_id: int, listing_id: int) -> None:
        return None


class FakeAssistantService:
    def list_conversations(self, user_id: int) -> dict:
        return {
            "items": [
                {
                    "id": 1,
                    "title": "大安區套房",
                    "updated_at": datetime(2026, 10, 27, tzinfo=timezone.utc),
                }
            ]
        }

    def get_conversation(self, conversation_id: int, user_id: int) -> dict:
        return {
            "id": conversation_id,
            "title": "大安區套房",
            "messages": [
                {
                    "id": 1,
                    "role": "assistant",
                    "content": "找到 2 間",
                    "cards": [sample_card()],
                    "comparison": None,
                    "relaxations": [],
                    "cards_total": 2,
                }
            ],
        }

    def delete_conversation(self, conversation_id: int, user_id: int) -> dict:
        return {"ok": True}

    def more_cards(self, request, user_id: int) -> dict:
        return {
            "items": [sample_card()],
            "total": 3,
            "page": request.page,
            "page_size": 6,
        }

    def chat_events(self, request, user_id: int):
        yield {"type": "status", "step": "understanding", "label": "正在理解…"}
        yield {
            "type": "result",
            "conversation_id": 1,
            "title": "測試",
            "messages": [],
        }


# ---------------------------------------------------------------------------
# 收藏與對話的假 repository
# ---------------------------------------------------------------------------


class FakeFavoriteRepository:
    def __init__(self) -> None:
        self.rows: list[tuple[int, int]] = []

    def listing_ids(self, user_id: int) -> list[int]:
        return [listing_id for uid, listing_id in reversed(self.rows) if uid == user_id]

    def exists(self, user_id: int, listing_id: int) -> bool:
        return (user_id, listing_id) in self.rows

    def add(self, user_id: int, listing_id: int) -> None:
        if not self.exists(user_id, listing_id):
            self.rows.append((user_id, listing_id))

    def remove(self, user_id: int, listing_id: int) -> None:
        self.rows = [row for row in self.rows if row != (user_id, listing_id)]


class FakeListingRepository:
    """`rows_for` 只回傳「仍在架上」的 id；其他方法不在這些測試範圍。"""

    def __init__(self, available: set[int]) -> None:
        self.available = available

    def rows_for(self, listing_ids, include_delisted: bool = False):
        return [
            (type("L", (), {"id": listing_id})(), None, True)
            for listing_id in listing_ids
            if listing_id in self.available
        ]


class FakeConversationRow:
    def __init__(self, conversation_id: int, title: str) -> None:
        self.id = conversation_id
        self.title = title
        self.context_ids: list[int] = []


class FakeMessageRow:
    _counter = 0

    def __init__(self, conversation_id: int, role: str, content: str, payload=None) -> None:
        FakeMessageRow._counter += 1
        self.id = FakeMessageRow._counter
        self.conversation_id = conversation_id
        self.role = role
        self.content = content
        self.payload = payload


class FakeConversationRepository:
    def __init__(self) -> None:
        self.conversations: dict[int, FakeConversationRow] = {}
        self.rows: dict[int, list[FakeMessageRow]] = {}
        self._next_id = 1

    def create(self, user_id: int, title: str) -> FakeConversationRow:
        conversation = FakeConversationRow(self._next_id, title)
        conversation.user_id = user_id  # type: ignore[attr-defined]
        self.conversations[conversation.id] = conversation
        self.rows[conversation.id] = []
        self._next_id += 1
        return conversation

    def get(self, conversation_id: int):
        return self.conversations.get(conversation_id)

    def list_for_user(self, user_id: int):
        return [
            row
            for row in self.conversations.values()
            if getattr(row, "user_id", None) == user_id
        ]

    def messages(self, conversation_id: int, limit: int | None = None):
        rows = self.rows.get(conversation_id, [])
        return rows[-limit:] if limit else rows

    def recent_messages(self, conversation_id: int, limit: int = 20):
        return self.messages(conversation_id, limit)

    def get_message(self, message_id: int):
        for rows in self.rows.values():
            for row in rows:
                if row.id == message_id:
                    return row
        return None

    def append(self, conversation, user_content: str, reply: str, extras: dict):
        rows = [
            FakeMessageRow(conversation.id, "user", user_content),
            FakeMessageRow(conversation.id, "assistant", reply, extras),
        ]
        self.rows[conversation.id].extend(rows)
        return rows

    def save_context(self, conversation, listing_ids: list[int]) -> None:
        conversation.context_ids = listing_ids

    def delete(self, conversation) -> None:
        self.conversations.pop(conversation.id, None)
        self.rows.pop(conversation.id, None)
