from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import ARRAY
from datetime import date, datetime
from .database import Base


class Listing(Base):
    __tablename__ = 'listing'
    __table_args__ = (
        ForeignKeyConstraint(
            ["source", "fk_source_listing_id"],
            ["lateterm.source_listings.source",
                "lateterm.source_listings.source_listing_id"],
            name="fk_listing_source_listing",
        ),
        UniqueConstraint(
            "source",
            "fk_source_listing_id",
            name="uq_listing_source_listing",
        ),
        {"schema": "lateterm"},
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    title: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    fk_source_listing_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    source_url: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    rent: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    pattern_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    identity_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    sqm_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    floor_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    full_address: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    transportation_text: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text),
        nullable=True
    )

    activity_text: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text),
        nullable=True
    )

    education_text: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text),
        nullable=True
    )

    facility_text: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text),
        nullable=True
    )

    pet_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    cook_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    rental_period: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    upload_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    upload_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True
    )

    crawled_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    kind: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    images: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text),
        nullable=True
    )
