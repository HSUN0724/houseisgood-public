from scripts import sync_591


def test_queries_fall_back_from_number_to_lane_and_street():
    queries = sync_591.address_queries("內湖區康樂街186巷1弄11號")

    assert queries == [
        ("內湖區康樂街186巷1弄11號", "nominatim"),
        ("內湖區康樂街186巷1弄", "nominatim_lane"),
        ("內湖區康樂街186巷", "nominatim_lane"),
        ("臺北市內湖區康樂街", "nominatim_street"),
    ]


def test_repeated_lane_character_is_collapsed():
    queries = sync_591.address_queries("信義區永吉路278巷巷46號")

    assert queries[1] == ("信義區永吉路278巷", "nominatim_lane")


def test_variant_road_name_is_tried():
    queries = sync_591.address_queries("北投區公館路167巷")

    assert ("臺北市北投區公舘路", "nominatim_street") in queries


def test_locate_stops_at_first_hit_after_cached_miss():
    seen: list[str] = []
    match = (25.0, 121.0, "matched", "康樂街, 內湖區, 臺北市, 臺灣")

    def lookup(query: str):
        seen.append(query)
        return match if query.endswith("巷") else (None, None, "not_found", None)

    hit, source = sync_591._locate("內湖區康樂街186巷1弄11號", lookup)

    assert hit == match
    assert source == "nominatim_lane"
    assert seen == ["內湖區康樂街186巷1弄11號", "內湖區康樂街186巷1弄", "內湖區康樂街186巷"]


def test_locate_skips_matches_outside_taipei():
    def lookup(query: str):
        return (25.0, 121.0, "matched", "中正路, 中正區, 基隆市, 臺灣")

    hit, _ = sync_591._locate("中正區中華路二段299號", lookup)

    assert hit is None


def test_locate_returns_none_when_every_query_misses():
    hit, source = sync_591._locate("大安區不存在路999號", lambda query: None)

    assert hit is None
    assert source == "nominatim"


def test_new_taipei_address_uses_its_own_city_for_street_query():
    queries = sync_591.address_queries("板橋區文化路二段1號")

    assert ("新北市板橋區文化路", "nominatim_street") in queries


def test_city_prefixed_address_is_not_duplicated():
    queries = sync_591.address_queries("新北市板橋區文化路二段1號")

    assert ("新北市板橋區文化路", "nominatim_street") in queries
    assert all("新北市新北市" not in query for query, _ in queries)


def test_locate_accepts_new_taipei_hit():
    match = (25.0, 121.4, "matched", "文化路, 板橋區, 新北市, 臺灣")

    hit, source = sync_591._locate("板橋區文化路二段1號", lambda query: match)

    assert hit == match
    assert source == "nominatim"


def test_locate_rejects_same_road_in_the_other_city():
    def lookup(query: str):
        return (25.0, 121.5, "matched", "文化路, 板橋區, 臺北市, 臺灣")

    hit, _ = sync_591._locate("板橋區文化路二段1號", lookup)

    assert hit is None


def test_keelung_address_is_never_geocoded():
    queried: list[str] = []

    def lookup(query: str):
        queried.append(query)
        return (25.0, 121.7, "matched", "仁愛路, 仁愛區, 基隆市, 臺灣")

    queries = sync_591.address_queries("仁愛區仁愛路1號")
    assert queries[0] == ("仁愛區仁愛路1號", "nominatim")
    assert all(source != "nominatim_street" for _, source in queries)
    assert sync_591._locate("仁愛區仁愛路1號", lookup)[0] is None
    assert queried == []


def test_scan_requests_both_regions(monkeypatch):
    calls = []

    def list_html(http, page, kind, region):
        calls.append((region, kind, page))
        return "<html></html>"

    monkeypatch.setattr(sync_591, "_list_html", list_html)
    monkeypatch.setattr(sync_591.ingest, "parse_total", lambda html: 30)
    monkeypatch.setattr(sync_591.ingest, "page_count", lambda total: 1)
    monkeypatch.setattr(sync_591.ingest, "parse_list_page", lambda html: [])

    class Session:
        def scalar(self, *args):
            return 0

    meta = sync_591.scan(Session(), None, (1,), (0, 0), dry_run=True)

    assert [region for region, _, _ in calls] == [1, 3]
    assert set(meta["kinds"]) == {"1-1", "3-1"}
