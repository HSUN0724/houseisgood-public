import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.database import engine
from app.models import SourceListing, Listing
from datetime import date, datetime


# 傳輸JOSN檔案用 by Feng

def import_house_data(file_path: str):

    with open(file_path, "r", encoding="utf-8") as f:
        houses = json.load(f)

    with Session(engine) as session:

        # 一次取得所有 591 source listing
        stmt = select(SourceListing).where(
            SourceListing.source == "591"
        )

        source_listings = session.scalars(stmt).all()

        # 591 house_id → DB PK
        source_map = {
            row.source_listing_id: row.id
            for row in source_listings
        }

        rows = []

        for house in houses:

            house_id = int(house["source_listing_id"])

            rows.append(
                Listing(
                    fk_source_listing_id=house_id,
                    title=house.get("title"),
                    rent=house.get("rent"),
                    source_url=house.get("source_url"),
                    identity_text=house.get("identity_text"),
                    sqm_text=house.get("sqm_text"),
                    floor_text=house.get("floor_text"),
                    full_address=house.get("full_address"),
                    transportation_text=house.get("transportation_text"),
                    activity_text=house.get("activity_text"),
                    education_text=house.get("education_text"),
                    facility_text=house.get("facility_text"),
                    pet_text=house.get("pet_text"),
                    cook_text=house.get("cook_text"),
                    rental_period=house.get("rental_period"),
                    description=house.get("description"),
                    upload_text=house.get("upload_text"),
                    upload_date=date.fromisoformat(
                        house["upload_date"]
                    ),
                    crawled_time=datetime.fromisoformat(
                        house["crawled_time"]
                    ),
                    kind=house.get("kind"),
                    source=house.get("source"),
                    images=house.get("images"),
                    pattern_text=house.get("pattern_text")

                )
            )

        session.add_all(rows)
        session.commit()

        print(f"成功匯入 {len(rows)} 筆")
