import argparse
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Listing, SourceListing
from app.models.database import engine


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _parse_source_id(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid source_listing_id: {value!r}") from exc


def select_import_rows(
    payload: list[dict[str, Any]],
    *,
    limit: int | None = None,
    require_address: bool = False,
) -> list[dict[str, Any]]:
    selected = (
        [
            row
            for row in payload
            if isinstance(row.get("full_address"), str)
            and row["full_address"].strip()
        ]
        if require_address
        else payload
    )
    return selected[:limit] if limit is not None else selected


def import_crawler_export(
    file_path: Path,
    limit: int | None = None,
    *,
    require_address: bool = False,
) -> int:
    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(
            f"Unable to read crawler export: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Crawler export is not valid JSON: {file_path}") from exc

    if not isinstance(payload, list) or any(not isinstance(row, dict) for row in payload):
        raise ValueError(
            "Crawler export must be a JSON array of listing objects")
    if limit is not None and limit <= 0:
        raise ValueError("Import limit must be greater than 0")
    payload = select_import_rows(
        payload,
        limit=limit,
        require_address=require_address,
    )

    now = datetime.now(timezone.utc)
    imported = 0
    with Session(engine) as session, session.begin():
        for raw in payload:
            source = str(raw.get("source") or "591")
            source_listing_id = _parse_source_id(raw.get("source_listing_id"))
            crawled_at = _parse_datetime(raw.get("crawled_time")) or now
            history_date = _parse_date(raw.get("upload_date"))
            values = {
                "source": source,
                "source_listing_id": source_listing_id,
                "kind": raw.get("kind"),
                "source_history_date": history_date,
                "first_seen_at": crawled_at,
                "last_seen_at": crawled_at,
                "is_active": True,
                "missing_count": 0,
                "delisted_at": None,
            }
            source_insert = insert(SourceListing).values(**values)
            source_upsert = source_insert.on_conflict_do_update(
                constraint="uq_source_listing",
                set_={
                    "kind": source_insert.excluded.kind,
                    "source_history_date": source_insert.excluded.source_history_date,
                    "last_seen_at": source_insert.excluded.last_seen_at,
                    "is_active": True,
                    "missing_count": 0,
                    "delisted_at": None,
                },
            ).returning(SourceListing.id)
            session.execute(source_upsert)

            listing_values = {
                "source": source,
                "fk_source_listing_id": source_listing_id,
                "title": raw.get("title"),
                "source_url": raw.get("source_url")
                or f"https://rent.591.com.tw/{source_listing_id}",
                "rent": raw.get("rent"),
                "pattern_text": raw.get("pattern_text"),
                "identity_text": raw.get("identity_text"),
                "sqm_text": raw.get("sqm_text"),
                "floor_text": raw.get("floor_text"),
                "full_address": raw.get("full_address"),
                "transportation_text": raw.get("transportation_text"),
                "activity_text": raw.get("activity_text"),
                "education_text": raw.get("education_text"),
                "facility_text": raw.get("facility_text"),
                "pet_text": raw.get("pet_text"),
                "cook_text": raw.get("cook_text"),
                "rental_period": raw.get("rental_period"),
                "description": raw.get("description"),
                "upload_text": raw.get("upload_text"),
                "upload_date": history_date,
                "crawled_time": crawled_at,
                "kind": raw.get("kind"),
                "images": raw.get("images") or [],
            }
            listing_insert = insert(Listing).values(**listing_values)
            listing_upsert = listing_insert.on_conflict_do_update(
                index_elements=[
                    Listing.source,
                    Listing.fk_source_listing_id,
                ],
                set_={
                    key: getattr(listing_insert.excluded, key)
                    for key in listing_values
                    if key not in {"source", "fk_source_listing_id"}
                },
            )
            session.execute(listing_upsert)
            imported += 1

    return imported


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Idempotently import a 591 crawler JSON export into PostgreSQL."
    )
    parser.add_argument("json_file", type=Path,
                        help="Crawler JSON export file")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Import at most this many listings from the export",
    )
    parser.add_argument(
        "--require-address",
        action="store_true",
        help="Import only listings with a populated address/area field",
    )
    args = parser.parse_args()
    count = import_crawler_export(
        args.json_file,
        limit=args.limit,
        require_address=args.require_address,
    )
    print(f"Imported or updated {count} listings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
