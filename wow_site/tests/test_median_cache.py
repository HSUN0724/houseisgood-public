"""`candidate_medians()` 的行程內快取。

中位數是排名路徑最貴的固定成本（PROD 實測 69 ms，每次 rank 都算一次），
但只隨資料同步變動，所以用短 TTL 快取。這裡只驗證快取行為，中位數本身的
正確性由 `test_search_query_guards` 與 PROD 簽章比對負責。
"""

from unittest.mock import MagicMock

from backend.repositories import listing_repository
from backend.repositories.listing_repository import ListingRepository
from backend.schemas.search import SearchRequest

MEDIANS = (2.0, 1.0, 1.0, 16.88, 564.0, 90.0, 0.667)


def _session():
    session = MagicMock()
    session.execute.return_value.one.return_value = MEDIANS
    return session


def test_identical_criteria_hit_the_cache():
    session = _session()
    repo = ListingRepository(session)

    first = repo.candidate_medians(SearchRequest())
    second = repo.candidate_medians(SearchRequest())

    assert first == second
    assert session.execute.call_count == 1


def test_page_and_sort_do_not_change_the_key():
    """翻頁與排序不影響候選集合，不該各自算一次中位數。"""
    session = _session()
    repo = ListingRepository(session)

    repo.candidate_medians(SearchRequest())
    repo.candidate_medians(SearchRequest(page=2, page_size=18))

    assert session.execute.call_count == 1


def test_different_criteria_are_cached_separately():
    session = _session()
    repo = ListingRepository(session)

    repo.candidate_medians(SearchRequest())
    repo.candidate_medians(SearchRequest(rent_min=10000))

    assert session.execute.call_count == 2


def test_expired_entry_is_recomputed(monkeypatch):
    monkeypatch.setattr(listing_repository, "MEDIAN_CACHE_TTL_SECONDS", -1.0)
    session = _session()
    repo = ListingRepository(session)

    repo.candidate_medians(SearchRequest())
    repo.candidate_medians(SearchRequest())

    assert session.execute.call_count == 2


def test_cached_dict_is_not_shared_with_callers():
    """回傳副本，呼叫端改動不會污染快取。"""
    session = _session()
    repo = ListingRepository(session)

    first = repo.candidate_medians(SearchRequest())
    first["bedrooms"] = 999.0
    second = repo.candidate_medians(SearchRequest())

    assert second["bedrooms"] == 2.0
    assert session.execute.call_count == 1


def test_lru_evicts_oldest_entry(monkeypatch):
    monkeypatch.setattr(listing_repository, "MEDIAN_CACHE_MAX_ENTRIES", 1)
    session = _session()
    repo = ListingRepository(session)

    repo.candidate_medians(SearchRequest())
    repo.candidate_medians(SearchRequest(rent_min=10000))
    repo.candidate_medians(SearchRequest())

    assert session.execute.call_count == 3
