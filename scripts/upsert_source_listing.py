from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.models import SourceListing
from app.models.database import engine


def upsert_source_listings(rows:list[dict]):
    if not rows:
        return

    stmt = insert(SourceListing)

    stmt = stmt.on_conflict_do_update(
        index_elements=[
            SourceListing.source,
            SourceListing.source_listing_id,
        ],
        set_ ={
            "kind": stmt.excluded.kind,
            "source_history_date": stmt.excluded.source_history_date,
            "last_seen_at": stmt.excluded.last_seen_at,
            "is_active": True,
            "missing_count": 0,
            "delisted_at": None,
        }
    )
    with engine.begin() as conn:
        conn.execute(stmt,rows)