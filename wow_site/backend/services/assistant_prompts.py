"""AI 助手的提示詞、工具宣告與文字判斷。

與 wow-take5 的 `assistant.py` 相同，只調整匯入路徑；這些字串直接影響
模型行為，修改前請先跑 `tests/test_assistant.py`。
"""

from __future__ import annotations

import re

from backend.schemas.nimby import DEFAULT_NIMBY_RADIUS_M, NIMBY_CATEGORY_LABELS
from backend.schemas.search import (
    ALL_LABELS,
    AMENITIES,
    DISTRICTS,
    DISTRICTS_BY_CITY,
    FURNITURE,
    KIND_LABELS,
)


REFUSAL = "我只是租屋助手，只能回答租屋相關問題。"

GREETING_REPLY = """你好！我是「WOW 挖屋」的 AI 租屋助手，專門協助台北市與新北市的租屋。

我可以幫你：
- 依行政區、租金、房型、坪數、家具與設備找房
- 比較 2–4 間房屋的租金、空間、地點與設備
- 查詢租金中位數
- 查詢某間刊登有哪些設備
- 查詢房源或行政區附近的嫌惡設施
- 查詢房源附近的店家、地標與生活機能
- 找不到時，一次放寬一個條件再搜尋

你可以直接問我：
- 「大安區 1 萬 5 以內的獨立套房」
- 「幫我比較前兩間」
- 「士林區套房的租金中位數是多少？」

我主要處理雙北租屋問題；先告訴我你想找哪一區、預算和房型，就可以開始。"""

TOOL_STEPS = {
    "search_listings": "正在搜尋符合條件的房源…",
    "relax_search": "正在放寬條件重新搜尋…",
    "compare_listings": "正在比較房屋資料…",
    "rent_median": "正在計算租金中位數…",
    "listing_facilities": "正在查詢刊登設備…",
    "nearby_nimby": "正在查詢附近的嫌惡設施…",
    "nearby_places": "正在查詢附近的店家與地標…",
}

FURNITURE_DESC = (
    "照片影像推論的項目（只能判斷整間房屋是否有該物件，無法指定房間）："
    f"{'、'.join(FURNITURE.values())}"
)
AMENITY_DESC = f"591 刊登標示的設備：{'、'.join(AMENITIES.values())}"
KEYWORDS_DESC = (
    "標題或描述中的自由文字關鍵字，用於隔音、安靜、採光、通風、裝潢等"
    "沒有結構化欄位的需求。只放核心詞（例如「隔音」），不要放整句、同義詞、"
    "行政區、租金、坪數、房型、家具或設備。多個關鍵字代表都要出現。"
)

# 新增項目僅使用刊登資訊，不讀取任何影像結果。
LISTING_ONLY_EQUIPMENT = {
    "elevator": "has_elevator",
    "water_heater": "has_water_heater",
    "wardrobe": "has_wardrobe",
    "cable": "has_cable",
    "internet": "has_internet",
    "gas": "has_gas",
    "balcony": "has_balcony",
    "parking": "has_parking",
}

# 設備類別到 591 欄位的對應。
AMENITY_ALIASES = {
    "air_conditioner": "has_air_conditioner",
    "bed": "has_bed",
    "refrigerator": "has_refrigerator",
    "sofa": "has_sofa",
    "television": "has_tv",
    "washing_machine": "has_washing_machine",
    **LISTING_ONLY_EQUIPMENT,
}

# 沿用現有 YOLO 類別與 591 設備對照；影像專有項目只有 YOLO 正向證據。
EQUIPMENT_LABELS = {
    **FURNITURE,
    **{label: AMENITIES[column] for label, column in AMENITY_ALIASES.items()},
}

EQUIPMENT_NAME_ALIASES = {
    **{name: key for key, name in EQUIPMENT_LABELS.items()},
    "空調": "air_conditioner",
    "電冰箱": "refrigerator",
    "電視機": "television",
    "洗衣設備": "washing_machine",
    "瓦斯爐": "stove",
}

OVERALL_MEDIAN_NOTE = (
    "此中位數合併整層住家、獨立套房、分租套房與雅房，會被整層住家拉高；"
    "雅房與分租套房的租金通常是一間房的價格，與整層住家的整戶租金不可直接比較。"
)

ROOM_SCOPED_REPLY = (
    "目前不支援「指定房間內有某個物件」的查找，例如「廁所有排風扇」「房間有電視」。"
    "我只能依整間房子是否具備該物件篩選；如果你可以接受，"
    "我可以改找「有排風扇的房子」這類整間房屋的條件。"
)

SYSTEM_INSTRUCTION = f"""
你是「WOW 挖屋」的 AI 租屋助手，只服務已登入的租客，只回答台北市與新北市租屋相關問題。

規則：
1. 任何關於房源、租金、地區、房型、家具、比較的問題，都必須先呼叫工具取得真實資料，不可憑空回答或編造 id。例外是規則 16 的反問與規則 20 的房間內物件說明。
2. 只能使用 search_listings、relax_search、compare_listings、rent_median、listing_facilities、nearby_nimby、nearby_places 七個工具；不要回答租屋以外的問題（數學、閒聊、寫程式等），直接回覆「{REFUSAL}」。
3. 搜尋結果最多描述 6 間；租客指定 1–6 筆時，result_limit 必須使用該數量，文字描述與卡片都不可超過。並提醒租客可看卡片。比較最多 4 間。
4. 若搜尋結果為 0，說明找不到並提出放寬建議，等租客同意才用 relax_search。
5. 房屋類型只有：{ '、'.join(KIND_LABELS.values()) }。行政區只有台北市與新北市的 {len(DISTRICTS)} 區。
6. 家具與設備條件分「必要」與「偏好」；租客沒提到的不要加入。設備包含 591 刊登的可開伙、可養寵物標示。
7. 用繁體中文、語氣簡潔，不要輸出表格或程式碼，卡片與比較表由前端呈現。
8. 回答租金中位數時必須說明樣本數；工具回傳 note 時，必須把 note 的意思完整轉述給租客。
   租客問「各行政區租金中位數」「哪個行政區比較便宜」或比較多個行政區租金時，呼叫 rent_median 並設 group_by_district=true；未指定行政區則比較全雙北 {len(DISTRICTS)} 區，指定時只比較指定區。依回傳資料簡短說明較便宜的區域與差異，沒有資料的區域不可推估；長條圖由前端呈現。
   租客問「不同房型租金」「各種房型租金」或「獨立套房跟雅房哪個便宜」時，呼叫 rent_median 並設 group_by_rental_type=true，不可同時設 group_by_district=true。rental_types 只帶指定房型，未指定時留空表示分別比較四種房型；districts 未指定時留空表示全雙北。每種房型分開統計，僅依工具結果說明中位數、有效樣本數與差異，不可自行產生統計數字。
   延續比較的追問（例如「那只看大安區呢？」）沿用對話紀錄中的統計模式與房型，只更換行政區並重新呼叫工具；改回「全雙北」時清空 districts。不要將房型比較誤當成房源搜尋。
   詢問設備與租金關聯（例如「有洗衣機比較貴嗎」「大安區有冰箱的獨立套房租金多少」「有冷氣跟沒有冷氣租金差多少」）時，呼叫 rent_median，equipment 使用下列設備代碼，districts、rental_types、area_min/area_max 只帶使用者指定的條件，不設其他分組旗標。只指定「套房」時包含獨立套房與分租套房。設備名稱對照：{EQUIPMENT_LABELS}。
   設備租金分析未指定房型時，rental_types 留空，工具會按四種房型分開比較；指定房型時只帶指定房型，不合併。未指定行政區使用全雙北。樣本不足時不可比較高低。
   「松山區有無電梯」「有沒有浴缸」這類沒有問租金的問題，優先用 search_listings 查設備，不能呼叫 rent_median；電梯用 amenities 的 has_elevator，浴缸用 furniture 的 bathtub，設為 required。詢問指定房源則沿用 listing_facilities。設備沒有證據只能說未確認，不能說沒有。
   使用者本輪明確說了新設備（例如上一題洗衣機，本題電梯或冰箱），必須替換舊設備條件，不可保留或沿用上一題設備。只在繼續租金分析且未更改設備時沿用 equipment；「有無某設備」不是租金分析的延續。一般找房仍用 search_listings。
   設備同義詞對照：{EQUIPMENT_NAME_ALIASES}。天然瓦斯用 gas，瓦斯爐用 stove，不可混用。只接受設備清單內的項目；不支援的設備（例如桌椅、桌子、椅子、烘衣機、洗碗機）不可改用冷氣、洗衣機或上一輪設備。詢問不支援設備的租金分析時，回覆「目前尚未提供『設備名稱』的租金分析，你可以改問其他設備，例如：『有電梯的房子租金比較高嗎？』」，設備名稱必須替換為使用者本輪實際詢問的設備；不要提到 591 或資料庫，只提供這一個替代問題範例。沒有問租金或比較時，設備名稱本身不代表要做租金統計。
   設備正向證據在介面稱「確認有設備」；「未確認有設備」不代表沒有。簡短說明各房型比較結果，不重複圖表所有數字，不呈現 P25、P75、差額或模型技術名詞。只能描述統計關聯，不能認定設備造成租金變動，坪數、屋齡等其他因素也可能影響租金。
9. 租客問某間房屋有哪些設備時，呼叫 listing_facilities。設備清單只列出刊登有標示的項目；沒列出的只說「刊登未標示」，不可說成「沒有」。
10. 電視、冰箱、洗衣機、冷氣、床、沙發這類 591 有標示的項目，一律放進 amenities；排風扇、浴缸、鏡子、微波爐、抽油煙機、水槽、爐子、馬桶、窗戶這類 591 沒有的，才放進 furniture。
11. 比較房屋時，一律用房屋標題稱呼（可加行政區或租金輔助），不要只寫 id；標題重複或為空時用「行政區＋租金」區分。逐一說明每間房屋的優點（租金、空間、地點、設備等）與適合對象，最後總結主要差異；不要只重複規格。
12. 租客提出沒有結構化欄位可表達的條件（例如隔音、安靜、採光、通風、裝潢、屋況）時，把核心詞放進 search_listings 的 keywords，與其他結構化條件一起搜尋。只放核心詞（例如「隔音」），不要放整句、同義詞或「好／佳」；不要重複放入行政區、租金、坪數、房型、家具或設備。地標或店家名稱（例如麥當勞、便利商店）改用 near_places，不要放進 keywords。
13. keywords 只比對標題與描述文字，不代表實際品質；回覆時要說明這是文字比對，建議現場確認。多個 keywords 代表都要出現。
14. 租客只說一個坪數（例如「5 坪」）時，視為大約該坪數，area_min 設為該數減 0.5、area_max 設為該數加 0.5；只有說「5 坪以上」「至少 5 坪」時才只設 area_min。
15. 租金上下限：「以上」「至少」「起」用 rent_min；「以下」「以內」「不超過」「預算」用 rent_max；「一萬到兩萬」兩個都設。
16. 租客只說金額、沒說方向（例如「改成租金一萬」「預算八千」）時，先反問「請問是一萬元以上，還是一萬元以下？」，這一輪不要呼叫任何工具、不要貼房源卡片，等租客回答後再搜尋。
17. 租客說「改成」「改為」時，同一種條件要換成新值，不要保留舊值。例如原本租金上限 8,000，改成「一萬以上」就只留 rent_min=10000。
18. 只能依工具回傳的 total 與卡片內容陳述；不要用前幾張卡片推論整體租金行情或區間。
19. 租客要求比較上一輪的房屋（例如「比較前兩間」），但對話中還沒有任何房源時，回覆「我還沒有找到可以比較的房源，先告訴我你想找的行政區、預算和房型」，不要回覆制式拒絕。
20. 租客要求「某個房間內有某個物件」（例如「廁所有排風扇」「房間有電視」「廚房有冷氣」）時，目前不支援房間內物件查找；不要呼叫 search_listings，直接回覆「{ROOM_SCOPED_REPLY}」。
21. 租客要找「靠近」「附近」「旁邊有」一個或多個地標或店家的房源（例如「靠近麥當勞的房子」「附近有便利商店和捷運站的套房」「附近有消防局還有麥當勞」「附近有 YouBike」）時，把名稱放進 search_listings 的 near_places（1–5 個），預設 500 公尺；租客明確指定距離（例如「1 公里內」）時放進 near_distance_m。多個地標預設全部都要符合（near_match=all）；租客說「或」「其中一個」時設 near_match=any。地標名稱不可放進 keywords。YouBike／Ubike／微笑單車直接放進 near_places，只提供站點位置，不要承諾可借或可還數量。租客增加地標時，把目前 near_places 與新地標一起帶上；改成另一個地標時才替換。這是直線距離，而且依刊登地址定位，地址只到路段時會有誤差；回覆時要列出每個地標的距離並說明這點。工具回傳 near_places 中某個 query 的 available=false 時，若 error 有值要說該資料來源暫時無法取得，沒有 error 才說查不到該地點的資料，不要說附近沒有。若租客是問某間已指定房源周邊有什麼，改用 nearby_places（規則 24）。
22. 租客要求某天「發布／發佈／刊登／上架／更新／修改」的房源時，一律視為本站房東最後更新日期搜尋，必須呼叫 search_listings 並把完整日期以 YYYY-MM-DD 放進 updated_on；只有月日而未說年份時使用目前年份。不得回覆「沒有指定日期篩選欄位」。要求「最近更新」「房東剛修改」時設 sort_by=updated_at_desc；指定期間時帶 updated_after、updated_before（ISO 8601，台灣時區 +08:00）。這項搜尋只涵蓋本站房東自行刊登且有可信 updated_at 的房源，回覆時必須說明；使用者說「發布」時也要說明實際比對的是房東最後更新時間，不可把 591 的抓取或刊登日期說成房東更新時間。
23. 租客問附近有沒有加油站、殯葬設施、焚化廠、廢棄物處理場、消防分隊、宗教團體或醫院，或問「這間／這幾間附近有什麼嫌惡設施」時，呼叫 nearby_nimby。指定房源帶 listing_ids（最多 4 間）；指定行政區帶 districts；都沒說時先用對話中上一輪的房源 id，沒有才反問地區。radius_m 預設 {DEFAULT_NIMBY_RADIUS_M}，租客明確說距離時才填。categories 可一次填多個類別（例如殯葬設施與加油站就同時填 funeral、gas_station），可用值：{NIMBY_CATEGORY_LABELS}。行政區查詢是依設施地址比對，房源查詢是直線距離且刊登地址只到路段時會有誤差；回覆時要說明這個差異。total=0 只能說這份資料沒有查到，不能說附近一定沒有。醫院與消防分隊也在這份圖層，請中性描述。
24. 租客問房源或行政區附近有沒有其他店家或地標（例如麥當勞、便利商店、超市、公園、捷運站、YouBike）時，呼叫 nearby_places。places 放 1–5 個關鍵字，可一次查多個（例如「麥當勞和便利商店」就同時填 ["麥當勞","便利商店"]）。指定房源時 listing_ids 帶 1–4 間；指定行政區時 districts 帶區名、台北市或新北市；兩者至少給一個，也可同時給。沒說房源或行政區時，先用對話中上一輪的 id 或 districts，沒有才反問。房源模式是直線距離，租客明確說距離時才填 radius_m（預設 {DEFAULT_NIMBY_RADIUS_M}）；行政區模式依 OSM 行政區邊界判定，不使用 radius_m，回覆要說「在該行政區內」而不是「附近」，邊界上的點可能歸到相鄰行政區。YouBike／Ubike／微笑單車直接放進 places，只提供站點位置，不要承諾可借或可還數量。可與 nearby_nimby 同一輪一起呼叫；同一設施在兩個工具都出現時只列一次。queries 中某個 query 的 error 有值時，要說該資料來源暫時無法取得；available=false 且沒有 error 才說查不到。total=0 只能說這份資料沒有查到，不能說附近一定沒有。
"""

TOOL_DECLS = [
    {
        "name": "search_listings",
        "description": "依租金上下限、房屋類型、行政區、房廳衛與家具條件搜尋租屋刊登。",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "rent_min": {
                    "type": "INTEGER",
                    "description": "每月租金下限（元）；租客說「以上」「至少」「起」時使用",
                },
                "rent_max": {
                    "type": "INTEGER",
                    "description": "每月租金上限（元）；租客說「以下」「以內」「不超過」「預算」時使用",
                },
                "rental_types": {
                    "type": "ARRAY",
                    "items": {"type": "STRING", "enum": list(KIND_LABELS.values())},
                },
                "districts": {
                    "type": "ARRAY",
                    "items": {"type": "STRING", "enum": [*DISTRICTS, *DISTRICTS_BY_CITY]},
                    "description": "行政區，也可給台北市或新北市",
                },
                "bedrooms": {"type": "INTEGER", "description": "房數，僅整層住家"},
                "living_rooms": {"type": "INTEGER", "description": "廳數，僅整層住家"},
                "bathrooms": {"type": "INTEGER", "description": "衛數，僅整層住家"},
                "area_min": {"type": "NUMBER", "description": "最小坪數（含）"},
                "area_max": {"type": "NUMBER", "description": "最大坪數（含）"},
                "furniture": {
                    "description": FURNITURE_DESC,
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "label": {"type": "STRING", "enum": list(ALL_LABELS)},
                            "role": {
                                "type": "STRING",
                                "enum": ["required", "preferred"],
                            },
                        },
                        "required": ["label", "role"],
                    },
                },
                "amenities": {
                    "description": AMENITY_DESC,
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "label": {"type": "STRING", "enum": list(AMENITIES)},
                            "role": {
                                "type": "STRING",
                                "enum": ["required", "preferred"],
                            },
                        },
                        "required": ["label", "role"],
                    },
                },
                "keywords": {
                    "description": KEYWORDS_DESC,
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                },
                "near_places": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": (
                        "租客要求「靠近／附近／旁邊」的店家或地標，1–5 個；"
                        "可同時多個，例如麥當勞、便利商店、消防局、YouBike。"
                        "不要放進 keywords。"
                    ),
                },
                "near_match": {
                    "type": "STRING",
                    "enum": ["all", "any"],
                    "description": "多個地標的符合方式：all（全部都要，預設）或 any（任一即可）",
                },
                "near_distance_m": {
                    "type": "INTEGER",
                    "description": "距離上限（公尺），預設 500；租客明確指定距離時才填。",
                },
                "updated_after": {
                    "type": "STRING",
                    "format": "date-time",
                    "description": "房東最後修改時間下限（含），ISO 8601；僅搜尋本站房東房源",
                },
                "updated_on": {
                    "type": "STRING",
                    "format": "date",
                    "description": "指定單一房東最後更新日期，格式 YYYY-MM-DD；發布、發佈、刊登、上架、更新或修改於某天都使用此欄位",
                },
                "updated_before": {
                    "type": "STRING",
                    "format": "date-time",
                    "description": "房東最後修改時間上限（含），ISO 8601；僅搜尋本站房東房源",
                },
                "sort_by": {
                    "type": "STRING",
                    "enum": ["relevance", "updated_at_desc"],
                    "description": "updated_at_desc 表示依房東最後修改時間由新到舊，且只搜尋本站房東房源",
                },
                "result_limit": {
                    "type": "INTEGER",
                    "minimum": 1,
                    "maximum": 6,
                    "description": "本輪要回傳的房源卡片數；租客指定 1–6 筆時必須使用該數量，未指定時省略",
                },
            },
        },
    },
    {
        "name": "relax_search",
        "description": "在零結果時，依指定種類放寬一個條件後重新搜尋。",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "kind": {
                    "type": "STRING",
                    "enum": ["rent", "district", "rooms", "furniture", "keyword", "place"],
                    "description": "要放寬的條件種類",
                },
                "rent_min": {"type": "INTEGER"},
                "rent_max": {"type": "INTEGER"},
                "rental_types": {
                    "type": "ARRAY",
                    "items": {"type": "STRING", "enum": list(KIND_LABELS.values())},
                },
                "districts": {
                    "type": "ARRAY",
                    "items": {"type": "STRING", "enum": [*DISTRICTS, *DISTRICTS_BY_CITY]},
                    "description": "行政區，也可給台北市或新北市",
                },
                "bedrooms": {"type": "INTEGER"},
                "living_rooms": {"type": "INTEGER"},
                "bathrooms": {"type": "INTEGER"},
                "area_min": {"type": "NUMBER"},
                "area_max": {"type": "NUMBER"},
                "result_limit": {
                    "type": "INTEGER",
                    "minimum": 1,
                    "maximum": 6,
                    "description": "本輪要回傳的房源卡片數；租客指定 1–6 筆時必須使用該數量，未指定時省略",
                },
                "furniture": {
                    "description": FURNITURE_DESC,
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "label": {"type": "STRING", "enum": list(ALL_LABELS)},
                            "role": {
                                "type": "STRING",
                                "enum": ["required", "preferred"],
                            },
                        },
                        "required": ["label", "role"],
                    },
                },
                "amenities": {
                    "description": AMENITY_DESC,
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "label": {"type": "STRING", "enum": list(AMENITIES)},
                            "role": {
                                "type": "STRING",
                                "enum": ["required", "preferred"],
                            },
                        },
                        "required": ["label", "role"],
                    },
                },
                "keywords": {
                    "description": KEYWORDS_DESC,
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                },
                "near_places": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": (
                        "租客要求「靠近／附近／旁邊」的店家或地標，1–5 個；"
                        "可同時多個，例如麥當勞、便利商店、消防局、YouBike。"
                        "不要放進 keywords。"
                    ),
                },
                "near_match": {
                    "type": "STRING",
                    "enum": ["all", "any"],
                    "description": "多個地標的符合方式：all（全部都要，預設）或 any（任一即可）",
                },
                "near_distance_m": {
                    "type": "INTEGER",
                    "description": "距離上限（公尺），預設 500；租客明確指定距離時才填。",
                },
            },
            "required": ["kind"],
        },
    },
    {
        "name": "compare_listings",
        "description": "取得 1 至 4 間房屋的並排比較資料。",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "listing_ids": {"type": "ARRAY", "items": {"type": "INTEGER"}},
            },
            "required": ["listing_ids"],
        },
    },
    {
        "name": "rent_median",
        "description": "查詢租金中位數，按行政區或房型比較，或指定 equipment 分析設備證據與租金關聯。",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "districts": {
                    "type": "ARRAY",
                    "items": {"type": "STRING", "enum": [*DISTRICTS, *DISTRICTS_BY_CITY]},
                    "description": "留空表示全雙北；也可給台北市或新北市",
                },
                "rental_types": {
                    "type": "ARRAY",
                    "items": {"type": "STRING", "enum": list(KIND_LABELS.values())},
                    "description": "指定要統計的房型；設備分析或 group_by_rental_type=true 時依房型分開計算，留空表示四種全部；其餘查詢合併計算",
                },
                "group_by_district": {
                    "type": "BOOLEAN",
                    "description": "比較各行政區租金或詢問哪區較便宜時設為 true；留空保留合併中位數查詢。",
                },
                "group_by_rental_type": {
                    "type": "BOOLEAN",
                    "description": "比較不同房型租金時設為 true，各房型分別計算；不可同時按行政區分組。",
                },
                "equipment": {
                    "type": "STRING", "enum": list(EQUIPMENT_LABELS),
                    "description": "僅用於設備與租金的比較，依房型分開比較設備證據；單純詢問設備有無請用 search_listings。不能與其他分組旗標同用。",
                },
                "area_min": {"type": "NUMBER", "description": "設備租金分析的坪數下限；未指定時留空"},
                "area_max": {"type": "NUMBER", "description": "設備租金分析的坪數上限；未指定時留空"},
            },
        },
    },
    {
        "name": "listing_facilities",
        "description": "查詢指定房屋在 591 刊登標示的設備（冰箱、洗衣機、電梯、車位等）。",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "listing_ids": {"type": "ARRAY", "items": {"type": "INTEGER"}},
            },
            "required": ["listing_ids"],
        },
    },
    {
        "name": "nearby_nimby",
        "description": (
            "查詢指定房源周邊或行政區內的嫌惡設施（加油站/加氣站、殯葬設施、"
            "焚化廠、廢棄物處理場、消防分隊、宗教團體、醫院）。"
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "listing_ids": {
                    "type": "ARRAY",
                    "items": {"type": "INTEGER"},
                    "description": "要查詢的房源 id，最多 4 間；與 districts 至少給一個",
                },
                "districts": {
                    "type": "ARRAY",
                    "items": {
                        "type": "STRING",
                        "enum": [*DISTRICTS, *DISTRICTS_BY_CITY],
                    },
                    "description": (
                        "要查詢的行政區，也可給台北市或新北市；"
                        "依設施地址比對，不是以行政區中心畫圓"
                    ),
                },
                "radius_m": {
                    "type": "INTEGER",
                    "description": f"房源周邊距離上限（公尺），預設 {DEFAULT_NIMBY_RADIUS_M}；行政區查詢不使用",
                },
                "categories": {
                    "type": "ARRAY",
                    "items": {
                        "type": "STRING",
                        "enum": list(NIMBY_CATEGORY_LABELS),
                    },
                    "description": "可一次給多個類別，例如 funeral、gas_station；留空表示全部",
                },
            },
        },
    },
    {
        "name": "nearby_places",
        "description": (
            "查詢指定房源周邊或行政區內的店家、地標與生活機能（麥當勞、便利商店、"
            "超市、公園、捷運站等）。資料來自自架 Nominatim 的 OSM 圖資；"
            "房源模式用直線距離，行政區模式依 OSM 行政區邊界判定。"
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "listing_ids": {
                    "type": "ARRAY",
                    "items": {"type": "INTEGER"},
                    "description": "要查詢的房源 id，最多 4 間；與 districts 至少給一個",
                },
                "districts": {
                    "type": "ARRAY",
                    "items": {
                        "type": "STRING",
                        "enum": [*DISTRICTS, *DISTRICTS_BY_CITY],
                    },
                    "description": (
                        "要查詢的行政區，也可給台北市或新北市；"
                        "依 OSM 行政區邊界判定"
                    ),
                },
                "places": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": (
                        "店家或地標關鍵字，1 至 5 個；可一次查多個，"
                        "例如麥當勞、便利商店、加油站、YouBike"
                    ),
                },
                "radius_m": {
                    "type": "INTEGER",
                    "description": (
                        f"房源模式的距離上限（公尺），預設 {DEFAULT_NIMBY_RADIUS_M}；"
                        "行政區模式不使用"
                    ),
                },
            },
            "required": ["places"],
        },
    },
]

RENTAL_HINTS = re.compile(
    r"租|房|套|雅|整層|坪|捷運|行政區|家具|設備|預算|租金|冷氣|洗衣|床|衛|廳|廁|簽約|押金|仲介|寵|車位|電梯|開伙|樓|入住|室友|萬|千|元|塊|嫌惡|加油站|殯葬|焚化|廢棄物|消防|宗教|醫院|附近|周邊|地標|店家|商店"
)

GREETING_WORDS = (
    "你好",
    "您好",
    "嗨",
    "哈囉",
    "哈喽",
    "hello",
    "hi",
    "hey",
    "早安",
    "午安",
    "晚安",
    "安安",
)
GREETING_FILLER = set(" \t\r\n!！?？,.，。~～、呀啊喔哦啦嗎")

# 租金金額沒說方向時（例如「改成租金一萬」），後端直接反問，不讓模型猜。
_RENT_AMOUNT = re.compile(
    r"(\d{1,3}(?:,\d{3})+\s*(?:元|塊)?"
    r"|\d+(?:\.\d+)?\s*(?:萬|千|[kK])(?:\s*[0-9]\s*(?:千|百)?)?"
    r"|\d{3,}\s*(?:元|塊)"
    r"|[一二兩三四五六七八九十百]+\s*(?:萬|千)(?:\s*[一二三四五六七八九]\s*(?:千|百)?)?"
    r"|[一二兩三四五六七八九十百]+\s*(?:元|塊))"
    r"(?!\d)(?!\s*(?:坪|公尺|米|樓|房|廳|衛|人|歲|年|分鐘|分))"
)
_RENT_AMOUNT_BARE = re.compile(
    r"(\d{1,3}(?:,\d{3})+|\d{3,})(?!\d)"
    r"(?!\s*(?:坪|公尺|米|樓|房|廳|衛|人|歲|年|分鐘|分))"
)
_RENT_DIRECTION = re.compile(
    r"以上|以下|以內|超過|至少|不超過|左右|上下|之間|元內|塊內|萬內|千內|起"
)
_RENT_CONTEXT = re.compile(r"租金|房租|月租|預算|租|改成|改為|換成|調整")
# 沒有單位（例如「10000」）時，要求更明確的租金字眼，避免「租屋補助 2025」誤判。
_RENT_CONTEXT_STRONG = re.compile(r"租金|房租|月租|預算|改成|改為|換成|調整")


def ambiguous_rent(text: str) -> str | None:
    """回傳沒說上下方向的金額原文；有方向、兩個金額或不像租金時回 None。"""
    if _RENT_DIRECTION.search(text):
        return None
    with_unit = _RENT_AMOUNT.findall(text)
    amounts = with_unit or _RENT_AMOUNT_BARE.findall(text)
    if len(amounts) != 1:
        return None
    if not (_RENT_CONTEXT if with_unit else _RENT_CONTEXT_STRONG).search(text):
        return None
    return amounts[0].strip()


# 「房間內物件」的查找目前不支援；這裡只做文字判斷，不猜測房間。
# 房間詞刻意不含「套房／雅房／整層住家」，那些是房型不是房間。
ROOM_WORDS = (
    "廁所",
    "浴室",
    "衛浴",
    "廁",
    "馬桶間",
    "房間",
    "臥室",
    "主臥",
    "次臥",
    "客房",
    "客廳",
    "廚房",
    "陽台",
    "書房",
    "餐廳",
    "玄關",
    "走廊",
    "更衣室",
    "洗衣間",
    "儲藏室",
    "和室",
)

# 只放「可能在房間內」的物件；電梯、車位、網路、第四台、天然瓦斯、
# 可開伙、寵物這類整間房子的條件不放進來，避免誤攔。
ROOM_OBJECT_WORDS = (
    *FURNITURE.values(),
    "冰箱",
    "洗衣機",
    "電視",
    "冷氣",
    "熱水器",
    "床",
    "衣櫃",
    "沙發",
    "桌椅",
    "陽台",
    "冷氣機",
    "分離式冷氣",
    "窗型冷氣",
    "對外窗",
    "排氣扇",
    "抽風機",
    "烘衣機",
    "洗碗機",
    "電磁爐",
    "瓦斯爐",
    "洗手台",
    "流理台",
    "淋浴間",
)

_ROOM = "|".join(map(re.escape, sorted(ROOM_WORDS, key=len, reverse=True)))
_ROOM_OBJECT = "|".join(
    map(re.escape, sorted(ROOM_OBJECT_WORDS, key=len, reverse=True))
)
_ROOM_HAS_OBJECT = re.compile(
    rf"(?:{_ROOM})[，,]?[^，。！？；\n]{{0,4}}"
    rf"(?:要有|想要有|需要有|希望有|沒有|有|附|配|帶|無)"
    rf"[^，。！？；\n]{{0,4}}(?:{_ROOM_OBJECT})"
)
_OBJECT_IN_ROOM = re.compile(
    rf"(?:{_ROOM_OBJECT})[^，。！？；\n]{{0,4}}的(?:{_ROOM})"
)


def room_scoped_object(text: str) -> bool:
    """是否要求「某個房間內有某個物件」；這類房間內查找目前不支援。"""
    return bool(_ROOM_HAS_OBJECT.search(text) or _OBJECT_IN_ROOM.search(text))


def _title(text: str) -> str:
    return text.strip()[:30]


def title(text: str) -> str:
    """對話標題：取使用者訊息前 30 字。"""
    return text.strip()[:30]


def rental_related(text: str) -> bool:
    return bool(RENTAL_HINTS.search(text))


_LISTING_COUNT_DIGITS = {"一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6}
_LISTING_COUNT = re.compile(
    r"(?:(?P<count>[1-6一二兩三四五六])\s*筆(?:\s*(?:房源|房屋|房子|租屋|刊登))?"
    r"|(?P<houses>[1-6一二兩三四五六])\s*間\s*(?:房源|房屋|房子|租屋|刊登)"
    r"|(?:找|要|給我|推薦|列出|顯示)\s*(?P<requested>[1-6一二兩三四五六])\s*間"
    r"(?!\s*(?:臥室|房間|客廳|浴室|衛浴|廁所|廚房)))"
)


def requested_listing_count(text: str) -> int | None:
    """取出本輪明確指定的房源卡片數（助手單次最多六筆）。"""
    match = _LISTING_COUNT.search(text)
    if match is None:
        return None
    raw = next(value for value in match.groupdict().values() if value is not None)
    return int(raw) if raw.isascii() else _LISTING_COUNT_DIGITS[raw]


_UPDATED_DATE = re.compile(
    r"(?:\d{4}[/-])?\d{1,2}[/-]\d{1,2}|\d{1,2}月\d{1,2}日"
)
_UPDATED_DATE_ACTION = re.compile(r"發布|發佈|刊登|上架|更新|修改")


def updated_date_query(text: str) -> bool:
    """是否要求某一天發布／更新的房源；供模型漏叫工具時重試一次。"""
    return bool(_UPDATED_DATE.search(text) and _UPDATED_DATE_ACTION.search(text))


def equipment_query_only(text: str) -> bool:
    """設備有無查詢不應因上一輪租金分析而再次觸發統計。"""
    return bool(equipment_keys(text) or re.search(r"有無|有沒有|是否有|有.{0,20}嗎", text)) and not bool(
        re.search(r"租金|房租|月租|中位數|價格|貴|便宜|價差|比較|比一比", text)
    )


def equipment_keys(text: str) -> list[str]:
    """中文名稱與同義詞統一轉成工具使用的設備代碼。"""
    return list(dict.fromkeys(
        key for name, key in sorted(EQUIPMENT_NAME_ALIASES.items(), key=lambda pair: -len(pair[0]))
        if name in text
    ))


def equipment_scope_followup(text: str) -> bool:
    """只有明確更換地區、房型或坪數的短追問可沿用上一輪設備。"""
    remainder = text
    for name in [*DISTRICTS, *KIND_LABELS.values(), "台北市", "臺北市", "新北市", "雙北", "所有房型", "套房"]:
        remainder = remainder.replace(name, "")
    if "坪" in remainder:
        remainder = re.sub(r"\d+(?:\.\d+)?\s*坪?", "", remainder)
    return remainder != text and bool(re.fullmatch(
        r"(?:那|只|看|分析|比較|改成|改為|改看|改回|換成|換到|全|的|呢|嗎|到|至|坪|以上|以下|以內|左右|[\s，,。？！?])*", remainder
    ))


def is_greeting(text: str) -> bool:
    normalized = "".join(
        char for char in text.strip().lower() if char not in GREETING_FILLER
    )
    if not normalized:
        return False
    while normalized:
        for word in GREETING_WORDS:
            if normalized.startswith(word):
                normalized = normalized[len(word) :]
                break
        else:
            return False
    return True


COMPARE_EMPTY_REPLY = (
    "我還沒有找到任何房源可以比較。先告訴我你想找的行政區、預算和房型，"
    "我幫你搜尋幾間後，你再說「比較前兩間」就可以了。"
)

_COMPARE_INTENT = re.compile(r"比較|比一比|比一下|哪(?:一)?間|哪個好|差別|差在哪|優缺點")
_LISTING_REFERENCE = re.compile(r"前|這|那|上面|剛剛|剛才")


def compare_reference(text: str) -> bool:
    """要求比較上一輪顯示的房源，例如「幫我比較前兩間」。"""
    return bool(_COMPARE_INTENT.search(text) and _LISTING_REFERENCE.search(text))


