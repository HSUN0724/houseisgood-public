"""預設排序的資料庫分頁：排序鍵、總數、與 Python 路徑的切換。"""

from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.repositories.listing_repository import ListingRepository
from backend.schemas.search import SearchRequest
from backend.services.search_service import SearchService


@pytest.fixture
def repo():
    engine = create_engine("sqlite://")
    with Session(engine) as session:
        for schema in ["lateterm", "app", "wow"]:
            session.execute(text(f"ATTACH DATABASE ':memory:' AS {schema}"))
        session.execute(text(
            "CREATE TABLE lateterm.listing ("
            "id INTEGER PRIMARY KEY, rent INTEGER, kind INTEGER, "
            "fk_source_listing_id INTEGER, upload_date DATE)"
        ))
        session.execute(text(
            "CREATE TABLE lateterm.source_listings ("
            "id INTEGER PRIMARY KEY, source_listing_id INTEGER, is_active BOOLEAN)"
        ))
        session.execute(text(
            "CREATE TABLE lateterm.ml_listing_features ("
            "id INTEGER PRIMARY KEY, source_listing_fk INTEGER, district TEXT, area_ping REAL)"
        ))
        yield ListingRepository(session)
    engine.dispose()


def _listing(session, listing_id, rent, upload_date, *, active=True, source=None, feature_id=None):
    source_id = source if source is not None else listing_id
    session.execute(
        text("INSERT INTO lateterm.listing VALUES (:id, :rent, 2, :source, :upload)"),
        {"id": listing_id, "rent": rent, "source": source_id, "upload": upload_date},
    )
    session.execute(
        text("INSERT INTO lateterm.source_listings VALUES (:id, :source, :active)"),
        {"id": feature_id or source_id, "source": source_id, "active": active},
    )
    session.execute(
        text("INSERT INTO lateterm.ml_listing_features VALUES (:id, :fk, '大安區', 10)"),
        {"id": feature_id or source_id, "fk": feature_id or source_id},
    )


def test_page_candidate_ids_sorts_by_rent_upload_date_and_id(repo):
    session = repo.session
    # 租金 9,000 先；同租金時刊登日期新到舊；NULL 視為最舊；最後用 id 決勝。
    _listing(session, 1, 10000, "2026-01-01")
    _listing(session, 2, 10000, "2026-02-01")
    _listing(session, 3, 10000, None)
    _listing(session, 4, 9000, "2026-01-01")
    _listing(session, 5, 10000, "2026-02-01")
    # 不符合範圍或已下架的不進候選。
    _listing(session, 6, 1000, "2026-02-01")
    _listing(session, 7, 5000, "2026-02-01", active=False)

    criterion = SearchRequest()
    keys, total = repo.page_candidate_keys(criterion, limit=3)
    assert [row[0] for row in keys] == [4, 2, 5]
    assert total == 5
    assert [row[0] for row in repo.page_candidate_keys(criterion, limit=10)[0]] == [
        4, 2, 5, 1, 3
    ]
    assert repo.candidate_count(criterion) == 5
    assert repo.page_candidate_keys(criterion, limit=0) == ([], 0)


def test_page_candidate_ids_deduplicates_repeated_source_listing(repo):
    session = repo.session
    _listing(session, 1, 10000, "2026-01-01")
    # source_listings 若對同一個 source_listing_id 有兩列，join 會讓 listing 出現兩次。
    session.execute(text("INSERT INTO lateterm.source_listings VALUES (90, 900, 1)"))
    session.execute(text("INSERT INTO lateterm.source_listings VALUES (91, 900, 1)"))
    session.execute(text("INSERT INTO lateterm.ml_listing_features VALUES (90, 90, '大安區', 10)"))
    session.execute(text("INSERT INTO lateterm.ml_listing_features VALUES (91, 91, '大安區', 10)"))
    session.execute(text("INSERT INTO lateterm.listing VALUES (2, 20000, 2, 900, '2026-01-01')"))

    criterion = SearchRequest()
    keys, total = repo.page_candidate_keys(criterion, limit=10)
    assert [row[0] for row in keys] == [1, 2]
    assert total == 2
    assert repo.candidate_count(criterion) == 2


class _Cards:
    @staticmethod
    def card(listing, feature, present, criterion, transit=None, renovation=None):
        return {"id": listing.id, "rent": listing.rent}


class _PagedRepository:
    def __init__(self, rows, landlord=()):
        self.rows = rows
        self.landlord = landlord
        self.page_limits = []
        self.candidate_rows_called = False

    def landlord_rows(self, criterion=None):
        return list(self.landlord)

    def page_candidate_keys(self, criterion, *, limit):
        self.page_limits.append(limit)
        return [
            (row.id, row.rent, row.upload_date, 0, 0.0) for row, _ in self.rows[:limit]
        ], len(self.rows)

    def candidates_by_ids(self, listing_ids):
        wanted = set(listing_ids)
        return [row for row in self.rows if row[0].id in wanted]

    def candidate_count(self, criterion, *, only_ids=None):
        if only_ids is not None:
            return len([row for row, _ in self.rows if row.id in set(only_ids)])
        return len(self.rows)

    def candidate_rows(self, criterion):
        self.candidate_rows_called = True
        return list(self.rows) + list(self.landlord)

    def counts(self, ids, labels):
        return {}

    def transit_map(self, ids):
        return {}

    def inferred_ids(self, ids):
        return set()

    def renovation_map(self, ids):
        return {}


def _row(listing_id, rent, upload_date=date(2026, 1, 1)):
    return (SimpleNamespace(id=listing_id, rent=rent, upload_date=upload_date), None)


def test_search_uses_database_paging_for_plain_criteria():
    repo = _PagedRepository([_row(2, 20000), _row(1, 10000), _row(3, 30000)])
    result = SearchService(repo, _Cards()).search(SearchRequest(page_size=2))

    assert repo.candidate_rows_called is False
    assert repo.page_limits
    assert result["total"] == 3
    assert [item["id"] for item in result["items"]] == [1, 2]
    assert [item["id"] for item in SearchService(repo, _Cards()).search(
        SearchRequest(page_size=2, page=2)
    )["items"]] == [3]


def test_paged_search_landlord_row_wins_on_591_id_collision():
    repo = _PagedRepository(
        [_row(1, 10000), _row(2, 20000)],
        landlord=[_row(1, 5000)],
    )
    result = SearchService(repo, _Cards()).search(SearchRequest())

    # 與 candidate_rows 相同：房東房源在 dict 後寫入，撞號時覆蓋 591。
    assert result["total"] == 2
    assert [(item["id"], item["rent"]) for item in result["items"]] == [
        (1, 5000),
        (2, 20000),
    ]


def test_paged_search_includes_landlord_rows_in_order():
    repo = _PagedRepository([_row(2, 20000)], landlord=[_row(100, 5000)])
    result = SearchService(repo, _Cards()).search(SearchRequest(page_size=1))

    assert result["total"] == 2
    assert [item["id"] for item in result["items"]] == [100]
    second = SearchService(repo, _Cards()).search(SearchRequest(page_size=1, page=2))
    assert [item["id"] for item in second["items"]] == [2]


@pytest.mark.parametrize(
    "criterion",
    [
        SearchRequest(near_places=["麥當勞"]),
        SearchRequest(sort_by="updated_at_desc"),
        SearchRequest(updated_after="2026-01-01T00:00:00+08:00"),
    ],
)
def test_python_sort_key_disables_database_paging(criterion):
    assert SearchService._can_page_in_db(criterion) is False


def test_preferred_filters_page_in_database():
    # 偏好的分母對所有候選相同，命中數就是排序鍵，可以整段下推給 PostgreSQL。
    assert SearchService._can_page_in_db(
        SearchRequest(furniture=[{"label": "window", "role": "preferred"}])
    )
    assert SearchService._can_page_in_db(
        SearchRequest(amenities=[{"label": "has_refrigerator", "role": "preferred"}])
    )


def test_renovation_filters_page_in_database():
    # 所選等級的機率最大值就是排序鍵，`listing_renovation` 的 listing_id 是主鍵。
    assert SearchService._can_page_in_db(
        SearchRequest(renovation_tiers=["premium"])
    )
    assert SearchService._can_page_in_db(
        SearchRequest(
            renovation_tiers=["standard", "premium"],
            furniture=[{"label": "window", "role": "preferred"}],
        )
    )


def test_required_filters_still_page_in_database():
    assert SearchService._can_page_in_db(SearchRequest())
    assert SearchService._can_page_in_db(
        SearchRequest(
            districts=["大安區"],
            keywords=["陽台"],
            furniture=[{"label": "window", "role": "required"}],
        )
    )
