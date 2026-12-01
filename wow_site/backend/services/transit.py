from __future__ import annotations

import math

import numpy as np
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.models.analytics import ListingTransit

EARTH_RADIUS_M = 6_371_000.0
UPSERT_BATCH_SIZE = 500
# 與 ETL 的 `house_stop` 半徑一致；超過這個距離就不算「附近有捷運／公車」。
TRANSIT_RADIUS_M = 1_500
MRT_STATIONS_PER_HOUSE = 3


def mrt_bucket(distance_m: int | None) -> str:
    """與 591 爬蟲相同的分桶門檻（`591_webcrawler/crawler/utils.py`）。"""
    if distance_m is None:
        return "no_mrt"
    if distance_m < 300:
        return "<300"
    if distance_m < 500:
        return "300-500"
    if distance_m < 800:
        return "500-800"
    return "800+"


def _radians(values: list[float]) -> np.ndarray:
    return np.radians(np.asarray(values, dtype=float))


def _distances(
    latitude: float,
    longitude: float,
    target_latitudes: np.ndarray,
    target_longitudes: np.ndarray,
) -> np.ndarray:
    lat = math.radians(latitude)
    lon = math.radians(longitude)
    delta_lat = target_latitudes - lat
    delta_lon = target_longitudes - lon
    haversine = (
        np.sin(delta_lat / 2.0) ** 2
        + math.cos(lat) * np.cos(target_latitudes) * np.sin(delta_lon / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.clip(haversine, 0.0, 1.0)))


def _upsert(db: Session, rows: list[dict]) -> None:
    for start in range(0, len(rows), UPSERT_BATCH_SIZE):
        batch = rows[start : start + UPSERT_BATCH_SIZE]
        statement = insert(ListingTransit).values(batch)
        statement = statement.on_conflict_do_update(
            index_elements=[ListingTransit.listing_id],
            set_={
                "mrt_station_key": statement.excluded.mrt_station_key,
                "mrt_station_name": statement.excluded.mrt_station_name,
                "mrt_distance_m": statement.excluded.mrt_distance_m,
                "bus_stop_uid": statement.excluded.bus_stop_uid,
                "bus_stop_name": statement.excluded.bus_stop_name,
                "bus_distance_m": statement.excluded.bus_distance_m,
                "computed_at": func.now(),
            },
        )
        db.execute(statement)


def _refresh_landlord_houses(
    db: Session,
    stations,
    stops,
    station_lat: np.ndarray,
    station_lon: np.ndarray,
    stop_lat: np.ndarray,
    stop_lon: np.ndarray,
) -> int:
    """房東房源直接住 `wow.house`，沒有 ETL 會算 `house_stop`，所以在這裡補。"""
    houses = db.execute(
        text(
            """
            select id, latitude, longitude
            from wow.house
            where source = 'landlord' and is_active
              and latitude is not null and longitude is not null
            order by id
            """
        )
    ).all()
    if not houses:
        return 0

    stop_rows: list[dict] = []
    feature_rows: list[dict] = []
    for house in houses:
        latitude, longitude = float(house.latitude), float(house.longitude)
        mrt_distances = _distances(latitude, longitude, station_lat, station_lon)
        mrt_hits = []
        for index in np.argsort(mrt_distances)[:MRT_STATIONS_PER_HOUSE]:
            distance = int(round(float(mrt_distances[index])))
            if distance <= TRANSIT_RADIUS_M:
                mrt_hits.append((int(index), distance))
        bus_distances = _distances(latitude, longitude, stop_lat, stop_lon)
        bus_index = int(np.argmin(bus_distances))
        bus_distance = int(round(float(bus_distances[bus_index])))
        if bus_distance > TRANSIT_RADIUS_M:
            bus_distance = None

        for order, (index, distance) in enumerate(mrt_hits):
            stop_rows.append(
                {
                    "house_id": house.id,
                    "mode": "mrt",
                    "sort_order": order,
                    "name": stations[index]["name_zh"],
                    "distance_m": distance,
                }
            )
        if bus_distance is not None:
            stop_rows.append(
                {
                    "house_id": house.id,
                    "mode": "bus",
                    "sort_order": 0,
                    "name": stops[bus_index]["name"],
                    "distance_m": bus_distance,
                }
            )

        nearest_mrt = mrt_hits[0][1] if mrt_hits else None
        feature_rows.append(
            {
                "house_id": house.id,
                "nearest_mrt_distance_m": nearest_mrt,
                "nearest_bus_distance_m": bus_distance,
                "has_mrt": nearest_mrt is not None,
                "mrt_distance_bucket": mrt_bucket(nearest_mrt),
            }
        )

    db.execute(
        text("delete from wow.house_stop where house_id = any(:ids)"),
        {"ids": [house.id for house in houses]},
    )
    if stop_rows:
        db.execute(
            text(
                """
                insert into wow.house_stop (house_id, mode, sort_order, name, distance_m)
                values (:house_id, :mode, :sort_order, :name, :distance_m)
                """
            ),
            stop_rows,
        )
    db.execute(
        text(
            """
            update wow.house_feature
            set nearest_mrt_distance_m = :nearest_mrt_distance_m,
                nearest_bus_distance_m = :nearest_bus_distance_m,
                has_mrt = :has_mrt,
                mrt_distance_bucket = :mrt_distance_bucket
            where house_id = :house_id
            """
        ),
        feature_rows,
    )
    return len(feature_rows)


def refresh_transit(db: Session, chunk_size: int = 250) -> int:
    listings = db.execute(
        text(
            """
            select id, latitude, longitude
            from lateterm.listing
            where latitude is not null and longitude is not null
            order by id
            """
        )
    ).all()
    stations = db.execute(
        text(
            """
            select station_key, name_zh, latitude, longitude
            from lateterm.mrt_stations
            where latitude is not null and longitude is not null
            """
        )
    ).mappings().all()
    stops = db.execute(
        text(
            """
            select stop_uid, name, latitude, longitude
            from app.bus_stops
            where latitude is not null and longitude is not null
            """
        )
    ).mappings().all()

    if not stations or not stops:
        return 0

    station_lat = _radians([float(row["latitude"]) for row in stations])
    station_lon = _radians([float(row["longitude"]) for row in stations])
    stop_lat = _radians([float(row["latitude"]) for row in stops])
    stop_lon = _radians([float(row["longitude"]) for row in stops])

    rows: list[dict] = []
    for start in range(0, len(listings), chunk_size):
        batch = listings[start : start + chunk_size]
        for listing in batch:
            mrt_distances = _distances(
                float(listing.latitude),
                float(listing.longitude),
                station_lat,
                station_lon,
            )
            mrt_index = int(np.argmin(mrt_distances))
            bus_distances = _distances(
                float(listing.latitude),
                float(listing.longitude),
                stop_lat,
                stop_lon,
            )
            bus_index = int(np.argmin(bus_distances))
            station = stations[mrt_index]
            stop = stops[bus_index]
            rows.append(
                {
                    "listing_id": listing.id,
                    "mrt_station_key": station["station_key"],
                    "mrt_station_name": station["name_zh"],
                    "mrt_distance_m": int(round(float(mrt_distances[mrt_index]))),
                    "bus_stop_uid": stop["stop_uid"],
                    "bus_stop_name": stop["name"],
                    "bus_distance_m": int(round(float(bus_distances[bus_index]))),
                }
            )

    if rows:
        _upsert(db, rows)
    landlord_count = _refresh_landlord_houses(
        db, stations, stops, station_lat, station_lon, stop_lat, stop_lon
    )
    db.commit()
    return len(rows) + landlord_count


def transit_map(db: Session, listing_ids: list[int] | None = None) -> dict[int, dict]:
    if listing_ids is not None and not listing_ids:
        return {}
    statement = select(
        ListingTransit.listing_id,
        ListingTransit.mrt_station_key,
        ListingTransit.mrt_station_name,
        ListingTransit.mrt_distance_m,
        ListingTransit.bus_stop_uid,
        ListingTransit.bus_stop_name,
        ListingTransit.bus_distance_m,
    )
    if listing_ids is not None:
        statement = statement.where(ListingTransit.listing_id.in_(listing_ids))
    return {
        row.listing_id: {
            "mrt_station_key": row.mrt_station_key,
            "mrt_station_name": row.mrt_station_name,
            "mrt_distance_m": row.mrt_distance_m,
            "bus_stop_uid": row.bus_stop_uid,
            "bus_stop_name": row.bus_stop_name,
            "bus_distance_m": row.bus_distance_m,
        }
        for row in db.execute(statement)
    }
