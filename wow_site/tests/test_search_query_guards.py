"""搜尋查詢的形狀守衛：去重、延後載入、重複條件與排序下推。

這裡不驗證結果（結果由 test_equipment_rent／test_search_service 的替身與
PROD 上的簽章比對負責），只釘住會影響效能的 SQL 形狀，避免之後改動又退回去。
"""

from unittest.mock import MagicMock

from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from backend.models.source import Listing
from backend.repositories.listing_repository import ListingRepository
from backend.schemas.search import SearchPreferences, SearchRequest


def _session(*, rows=()):
    session = MagicMock()
    session.execute.return_value.all.return_value = list(rows)
    session.execute.return_value.first.return_value = None
    session.execute.return_value.__iter__.side_effect = lambda: iter([])
    session.scalars.return_value.all.return_value = []
    return session


def _compiled(stmt) -> str:
    return str(stmt.compile(dialect=postgresql.dialect()))


def test_counts_reads_the_deduplicated_detection_table():
    """命中標籤改查去重後的 `wow.listing_detection`，不再掃照片層級資料。"""
    session = _session()
    ListingRepository(session).counts(None, ("window",))

    sql = _compiled(session.execute.call_args.args[0])
    assert "wow.listing_detection" in sql
    assert "app.image_detections" not in sql
    assert "listing_photo_feature" not in sql


def test_candidate_rows_defers_description():
    """`description` 只給詳情頁用；搜尋候選（兩萬多筆）不載入它。"""
    session = _session()
    ListingRepository(session).candidate_rows(SearchRequest())

    sql = _compiled(session.execute.call_args.args[0])
    assert "lateterm.listing.description" not in sql


def test_required_furniture_adds_inference_condition_once():
    """`app.listing_inference` 與 label 無關，不能每個 required 家具各加一次。"""
    repo = ListingRepository(_session())
    criterion = SearchRequest(
        furniture=[
            {"label": "window", "role": "required"},
            {"label": "sink", "role": "required"},
        ]
    )

    sql = _compiled(select(Listing.id).where(*repo._conditions(criterion)))

    assert sql.count("FROM app.listing_inference") == 1
    assert sql.count("FROM (SELECT wow.listing_detection") == 2


def test_page_candidate_keys_pushes_renovation_probability_to_sql():
    """裝潢機率在 SQL 取最大值並排序；不要把候選搬回 Python 再排。"""
    session = _session()
    ListingRepository(session).page_candidate_keys(
        SearchRequest(renovation_tiers=["standard", "premium"]), limit=18
    )

    sql = _compiled(session.execute.call_args.args[0])
    assert "greatest(wow.listing_renovation.p_standard, wow.listing_renovation.p_premium)" in sql
    assert "candidates.renovation DESC" in sql


def test_page_candidate_keys_pushes_preferred_hits_to_sql():
    """偏好命中數在 SQL 算好並當第一排序鍵；只回當頁。"""
    session = _session()
    ListingRepository(session).page_candidate_keys(
        SearchRequest(furniture=[{"label": "window", "role": "preferred"}]),
        limit=18,
    )

    sql = _compiled(session.execute.call_args.args[0])
    # 去重後的標籤表直接計數即可，不必再 DISTINCT。
    assert "wow.listing_detection" in sql
    assert "coalesce(preferred_hits.hits, %(coalesce_1)s) DESC" in sql
    assert "LIMIT" in sql


def test_rank_rows_selects_lightweight_columns_without_orm():
    """`ranked()` 的候選只取評分欄位；交通與是否推論用 LEFT JOIN 帶回來。"""
    session = _session()
    ListingRepository(session).rank_rows(SearchRequest())

    sql = _compiled(session.execute.call_args.args[0])
    assert "LEFT OUTER JOIN app.listing_transit" in sql
    assert "LEFT OUTER JOIN app.listing_inference" in sql
    # 只取評分需要的欄位：不載入 title／description 這些大欄位。
    assert "lateterm.listing.title" not in sql
    assert "lateterm.listing.description" not in sql


def test_rank_rows_fetches_furniture_presence_with_exists():
    """好感家具的命中用 EXISTS 併進同一趟掃描，不再另外跑 `counts()`。"""
    session = _session()
    ListingRepository(session).rank_rows(
        SearchRequest(furniture=[{"label": "window", "role": "preferred"}])
    )

    sql = _compiled(session.execute.call_args.args[0])
    assert "EXISTS" in sql
    assert "FROM (SELECT wow.listing_detection" in sql
    # 沒有傳家具時不該多這一欄。
    session = _session()
    ListingRepository(session).rank_rows(SearchRequest())
    assert "EXISTS" not in _compiled(session.execute.call_args.args[0])


def test_rank_scored_page_pushes_scores_to_sql():
    """生活優先的分數、排序與分頁都在 SQL 完成，只回當頁。"""
    session = _session()
    ListingRepository(session).rank_scored_page(
        SearchRequest(
            furniture=[{"label": "window", "role": "preferred"}],
            amenities=[{"label": "has_tv", "role": "preferred"}],
        ),
        SearchPreferences(
            priorities=[
                {"key": "mrt_500"},
                {"key": "elevator"},
                {"key": "bedrooms"},
                {"key": "area"},
            ]
        ),
        {"bedrooms": 2.0, "bathrooms": 1.0, "living_rooms": 1.0, "area": 16.0,
         "mrt_500": 500.0, "bus_500": 100.0, "floor_ratio": 0.5},
        limit=18,
    )

    sql = _compiled(session.execute.call_args.args[0])
    # basic = 40 × 命中權重 ÷ 已選權重；中位數以常數帶入（不再開 CTE）。
    assert "/ CAST(" in sql
    assert "has_tv" in sql
    assert "percentile_cont(" not in sql
    assert "count(*) OVER ()" in sql
    assert "sum(CASE" in sql
    assert "LIMIT" in sql


def test_map_rows_samples_with_hashtext():
    """地圖標記用 `hashtext()` 抽樣，不用較貴的 `md5()`；碰撞用 id 決勝。"""
    session = _session()
    ListingRepository(session).map_rows(SearchRequest(), limit=3000)

    sql = _compiled(session.execute.call_args.args[0])
    assert "hashtext(" in sql
    assert "md5(" not in sql
    assert "ORDER BY hashtext(" in sql
    assert "lateterm.listing.id" in sql.split("ORDER BY", 1)[1]


def test_candidate_medians_uses_percentile_cont():
    """中位數在資料庫算，不必把兩萬多筆欄位搬回 Python。"""
    session = _session()
    ListingRepository(session).candidate_medians(SearchRequest())

    sql = _compiled(session.execute.call_args.args[0])
    assert sql.count("percentile_cont(") == 7
    assert "median_candidates" in sql


def test_two_char_keyword_uses_bigram_index_only():
    """2 字關鍵字：bigram 交集就是精確結果，不必再 ILIKE。"""
    repo = ListingRepository(_session())
    sql = _compiled(
        select(Listing.id).where(*repo._conditions(SearchRequest(keywords=["採光"])))
    )
    assert "wow.listing_bigram" in sql
    assert "@>" in sql
    assert "ILIKE" not in sql


def test_long_keyword_uses_bigram_then_ilike_verification():
    """3 字以上：bigram 是必要條件，再用 ILIKE 驗證實際字串。"""
    repo = ListingRepository(_session())
    sql = _compiled(
        select(Listing.id).where(
            *repo._conditions(SearchRequest(keywords=["獨立套房"]))
        )
    )
    assert "wow.listing_bigram" in sql
    assert sql.count("ILIKE") == 2


def test_single_char_keyword_falls_back_to_ilike():
    """1 字無法產生 bigram，仍走原本的 ILIKE。"""
    repo = ListingRepository(_session())
    sql = _compiled(
        select(Listing.id).where(*repo._conditions(SearchRequest(keywords=["窗"])))
    )
    assert "wow.listing_bigram" not in sql
    assert sql.count("ILIKE") == 2


def test_rank_rows_handles_required_furniture():
    """`rank_rows()` 會 LEFT JOIN `listing_inference`；required 家具的 EXISTS
    不能被自動關聯掉（曾因此在正式站產生 500）。

    沒有 `.correlate_except(ListingInference)` 時，這裡會拋
    `InvalidRequestError: ... returned no FROM clauses`。
    """
    session = _session()
    ListingRepository(session).rank_rows(
        SearchRequest(furniture=[{"label": "window", "role": "required"}])
    )

    sql = _compiled(session.execute.call_args.args[0])
    assert "FROM app.listing_inference" in sql
