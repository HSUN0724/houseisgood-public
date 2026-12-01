from datetime import datetime, date

from sqlalchemy import (
    BigInteger,
    Integer,
    String,
    Boolean,
    Date,
    DateTime,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base


class SourceListing(Base):
    __tablename__ = "source_listings"
    __table_args__ = {"schema": "lateterm"}

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    source_listing_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    kind: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    source_history_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True
    )

    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    delisted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    missing_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    __table_args__ = (
        UniqueConstraint(
            "source",
            "source_listing_id",
            name="uq_source_listing"
        ),
        {
            "schema": "lateterm"
        }
    )
