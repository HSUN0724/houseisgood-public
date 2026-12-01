"""偏好排序下推 SQL：命中數的計算與排序（在記憶體資料庫驗證語意）。

`page_candidate_keys()` 把偏好命中數算在 SQL 裡當第一排序鍵。分母對所有
候選都相同，所以「命中數」排序等價於原本 Python 的「命中率」排序；這裡
釘住命中數的來源與去重規則。
"""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.repositories.listing_repository import ListingRepository
from backend.schemas.search import SearchRequest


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
            "id INTEGER PRIMARY KEY, source_listing_fk INTEGER, district TEXT, "
            "area_ping REAL, has_elevator BOOLEAN)"
        ))
        # 去重後的偵測標籤表（正式環境由同步腳本建立）。
        session.execute(text(
            "CREATE TABLE wow.listing_detection ("
            "listing_id INTEGER, label TEXT, confidence REAL, "
            "PRIMARY KEY (listing_id, label))"
        ))
        yield ListingRepository(session)
    engine.dispose()


def _listing(session, listing_id, rent, *, elevator=False):
    session.execute(
        text("INSERT INTO lateterm.listing VALUES (:id, :rent, 2, :source, '2026-01-01')"),
        {"id": listing_id, "rent": rent, "source": listing_id},
    )
    session.execute(
        text("INSERT INTO lateterm.source_listings VALUES (:id, :source, 1)"),
        {"id": listing_id, "source": listing_id},
    )
    session.execute(
        text(
            "INSERT INTO lateterm.ml_listing_features "
            "VALUES (:id, :fk, '大安區', 10, :elevator)"
        ),
        {"id": listing_id, "fk": listing_id, "elevator": elevator},
    )


def _detection(session, listing_id, label, confidence=0.9):
    # 兩個來源已在同步時合併去重；(listing, label) 是主鍵，重複寫入取較高信心。
    session.execute(
        text(
            "INSERT INTO wow.listing_detection (listing_id, label, confidence) "
            "VALUES (:id, :label, :confidence) "
            "ON CONFLICT (listing_id, label) DO UPDATE "
            "SET confidence = max(confidence, excluded.confidence)"
        ),
        {"id": listing_id, "label": label, "confidence": confidence},
    )


def test_preferred_furniture_orders_by_hit_count(repo):
    session = repo.session
    _listing(session, 1, 9000)
    _listing(session, 2, 8000)
    _listing(session, 3, 7000)
    _listing(session, 4, 6000)
    _detection(session, 1, "window")
    _detection(session, 2, "window")
    # 同一筆 listing 重複寫入（兩個來源），仍然只算一次命中。
    _detection(session, 4, "window")
    _detection(session, 4, "window")

    criterion = SearchRequest(
        furniture=[{"label": "window", "role": "preferred"}]
    )
    keys, total = repo.page_candidate_keys(criterion, limit=10)

    assert total == 4
    # 命中 1 的在前（同分時租金低的先），命中的三筆都算 1 次。
    assert [(row[0], row[3]) for row in keys] == [(4, 1), (2, 1), (1, 1), (3, 0)]


def test_preferred_amenity_orders_by_flag(repo):
    session = repo.session
    _listing(session, 1, 9000)
    _listing(session, 2, 8000)
    _listing(session, 3, 7000, elevator=True)

    criterion = SearchRequest(
        amenities=[{"label": "has_elevator", "role": "preferred"}]
    )
    keys, _ = repo.page_candidate_keys(criterion, limit=10)

    assert [(row[0], row[3]) for row in keys] == [(3, 1), (2, 0), (1, 0)]


def test_preferred_furniture_and_amenity_add_up(repo):
    session = repo.session
    _listing(session, 1, 9000, elevator=True)
    _listing(session, 2, 8000)
    _listing(session, 3, 7000)
    _detection(session, 1, "window")
    _detection(session, 2, "window")
    _detection(session, 2, "sink")

    criterion = SearchRequest(
        furniture=[
            {"label": "window", "role": "preferred"},
            {"label": "sink", "role": "preferred"},
        ],
        amenities=[{"label": "has_elevator", "role": "preferred"}],
    )
    keys, _ = repo.page_candidate_keys(criterion, limit=10)

    # listing 2 命中家具兩個（2 分），listing 1 命中家具 + 電梯（2 分），
    # 同分時租金低的先；listing 3 沒有命中。
    assert [(row[0], row[3]) for row in keys] == [(2, 2), (1, 2), (3, 0)]


def test_no_preferred_keeps_rent_first(repo):
    session = repo.session
    _listing(session, 1, 9000, elevator=True)
    _listing(session, 2, 8000)
    _detection(session, 2, "window")

    keys, total = repo.page_candidate_keys(SearchRequest(), limit=10)

    assert total == 2
    assert [(row[0], row[3]) for row in keys] == [(2, 0), (1, 0)]
