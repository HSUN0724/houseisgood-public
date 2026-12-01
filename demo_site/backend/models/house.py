from typing import Optional
import datetime
import decimal

from sqlalchemy import Date, ForeignKey, Integer, Numeric, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base


class HouseRaw(Base):
    __tablename__ = 'house_raw'

    title: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    pattern_text: Mapped[str] = mapped_column(String(16), nullable=False)
    rent: Mapped[int] = mapped_column(Integer, nullable=False)
    sqm_text: Mapped[str] = mapped_column(String(16), nullable=False)
    floor_text: Mapped[str] = mapped_column(String(16), nullable=False)
    full_address: Mapped[str] = mapped_column(String(64), nullable=False)
    pet_text: Mapped[str] = mapped_column(String(8), nullable=False)
    cook_text: Mapped[str] = mapped_column(String(8), nullable=False)
    rental_period: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    upload_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    upload_text: Mapped[str] = mapped_column(String(32), nullable=False)
    crawled_time: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    house_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    identity_text: Mapped[Optional[str]] = mapped_column(String(16))

    house_processed: Mapped[Optional['HouseProcessed']] = relationship('HouseProcessed', uselist=False, back_populates='house')
    house_raw_facility: Mapped[list['HouseRawFacility']] = relationship(
        'HouseRawFacility', back_populates='house', order_by='HouseRawFacility.sort_order'
    )
    house_raw_image: Mapped[list['HouseRawImage']] = relationship(
        'HouseRawImage', back_populates='house', order_by='HouseRawImage.sort_order'
    )
    house_raw_text: Mapped[list['HouseRawText']] = relationship(
        'HouseRawText', back_populates='house', order_by='(HouseRawText.category, HouseRawText.sort_order)'
    )


class HouseProcessed(Base):
    __tablename__ = 'house_processed'

    kind: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    rent: Mapped[int] = mapped_column(Integer, nullable=False)
    sqm: Mapped[decimal.Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    rps: Mapped[decimal.Decimal] = mapped_column(Numeric(16, 6), nullable=False)
    pet: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    cook: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    upload_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    floor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    floor_total: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    floor_is_basement: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    floor_is_rooftop_addition: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    floor_is_whole_building: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    transport_has_mrt: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    transport_mrt_distance_bucket: Mapped[str] = mapped_column(String(16), nullable=False)
    facility_refrigerator: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_washing_machine: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_tv: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_air_conditioner: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_water_heater: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_bed: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_wardrobe: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_gas: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_sofa: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_table: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_internet: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_cable: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_elevator: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_parking: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_balcony: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_balcony_count: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    facility_score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    house_id: Mapped[str] = mapped_column(ForeignKey('house_raw.house_id'), primary_key=True)
    pattern_layout_type: Mapped[Optional[str]] = mapped_column(String(16))
    pattern_bedrooms: Mapped[Optional[int]] = mapped_column(SmallInteger)
    pattern_living_rooms: Mapped[Optional[int]] = mapped_column(SmallInteger)
    pattern_bathrooms: Mapped[Optional[int]] = mapped_column(SmallInteger)
    identity_student: Mapped[Optional[int]] = mapped_column(SmallInteger)
    identity_worker: Mapped[Optional[int]] = mapped_column(SmallInteger)
    identity_family: Mapped[Optional[int]] = mapped_column(SmallInteger)
    floor_current_start: Mapped[Optional[int]] = mapped_column(SmallInteger)
    floor_current_end: Mapped[Optional[int]] = mapped_column(SmallInteger)
    floor_ratio: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(6, 3))
    address_district: Mapped[Optional[str]] = mapped_column(String(16))
    address_road: Mapped[Optional[str]] = mapped_column(String(16))
    transport_nearest_mrt_distance_m: Mapped[Optional[int]] = mapped_column(Integer)
    transport_nearest_bus_distance_m: Mapped[Optional[int]] = mapped_column(Integer)
    activity_shopping_center_count: Mapped[Optional[int]] = mapped_column(SmallInteger)
    activity_restaurant_count: Mapped[Optional[int]] = mapped_column(SmallInteger)
    education_elementary: Mapped[Optional[int]] = mapped_column(SmallInteger)
    education_middle: Mapped[Optional[int]] = mapped_column(SmallInteger)
    education_college: Mapped[Optional[int]] = mapped_column(SmallInteger)
    education_nearest_elementary_m: Mapped[Optional[int]] = mapped_column(Integer)
    education_nearest_middle_m: Mapped[Optional[int]] = mapped_column(Integer)
    education_nearest_college_m: Mapped[Optional[int]] = mapped_column(Integer)

    house: Mapped[Optional['HouseRaw']] = relationship('HouseRaw', back_populates='house_processed')
    house_processed_stop: Mapped[list['HouseProcessedStop']] = relationship(
        'HouseProcessedStop', back_populates='house', order_by='(HouseProcessedStop.mode, HouseProcessedStop.sort_order)'
    )


class HouseRawFacility(Base):
    __tablename__ = 'house_raw_facility'

    house_id: Mapped[str] = mapped_column(ForeignKey('house_raw.house_id'), primary_key=True)
    sort_order: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    tag: Mapped[str] = mapped_column(String(16), nullable=False)

    house: Mapped['HouseRaw'] = relationship('HouseRaw', back_populates='house_raw_facility')


class HouseRawImage(Base):
    __tablename__ = 'house_raw_image'

    house_id: Mapped[str] = mapped_column(ForeignKey('house_raw.house_id'), primary_key=True)
    sort_order: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    url: Mapped[str] = mapped_column(String(128), nullable=False)

    house: Mapped['HouseRaw'] = relationship('HouseRaw', back_populates='house_raw_image')


class HouseRawText(Base):
    __tablename__ = 'house_raw_text'

    house_id: Mapped[str] = mapped_column(ForeignKey('house_raw.house_id'), primary_key=True)
    category: Mapped[str] = mapped_column(String(16), primary_key=True)
    sort_order: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    line_text: Mapped[str] = mapped_column(String(64), nullable=False)

    house: Mapped['HouseRaw'] = relationship('HouseRaw', back_populates='house_raw_text')


class HouseProcessedStop(Base):
    __tablename__ = 'house_processed_stop'

    house_id: Mapped[str] = mapped_column(ForeignKey('house_processed.house_id'), primary_key=True)
    mode: Mapped[str] = mapped_column(String(8), primary_key=True)
    sort_order: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(32), nullable=False)
    distance_m: Mapped[int] = mapped_column(Integer, nullable=False)

    house: Mapped['HouseProcessed'] = relationship('HouseProcessed', back_populates='house_processed_stop')
