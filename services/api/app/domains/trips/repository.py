import uuid
from datetime import datetime
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import TripStatus
from app.core.geo import EARTH_RADIUS_KM
from app.domains.trips.models import Trip, TripEvent, TripGpsLog, TripRating

DRIVING = (
    TripStatus.MATCHED,
    TripStatus.DRIVER_ARRIVING,
    TripStatus.QR_VERIFIED,
    TripStatus.IN_PROGRESS,
)


async def get_trip(db: AsyncSession, trip_id: uuid.UUID) -> Trip | None:
    return await db.get(Trip, trip_id)


async def lock_trip(db: AsyncSession, trip: Trip) -> None:
    await db.refresh(trip, with_for_update=True)


async def count_ratings(db: AsyncSession, driver_id: uuid.UUID) -> int:
    stmt = select(func.count(TripRating.id)).where(TripRating.driver_id == driver_id)
    return int((await db.execute(stmt)).scalar_one())


async def last_gps_log(
    db: AsyncSession, trip_id: uuid.UUID, *, since: datetime | None = None
) -> TripGpsLog | None:
    stmt = select(TripGpsLog).where(TripGpsLog.trip_id == trip_id)
    if since is not None:
        stmt = stmt.where(TripGpsLog.recorded_at >= since)
    stmt = stmt.order_by(TripGpsLog.recorded_at.desc()).limit(1)
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_trip_by_idempotency_key(db: AsyncSession, key: str) -> Trip | None:
    stmt = select(Trip).where(Trip.idempotency_key == key)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_trips_for_user(
    db: AsyncSession, user_id: uuid.UUID, *, limit: int = 20, before: datetime | None = None
) -> list[Trip]:
    stmt = select(Trip).where(or_(Trip.rider_id == user_id, Trip.driver_id == user_id))
    if before is not None:
        stmt = stmt.where(Trip.requested_at < before)
    stmt = stmt.order_by(Trip.requested_at.desc()).limit(min(limit, 100))
    return list((await db.execute(stmt)).scalars().all())


async def get_driving_trip(db: AsyncSession, driver_id: uuid.UUID) -> Trip | None:
    stmt = (
        select(Trip)
        .where(
            Trip.driver_id == driver_id,
            Trip.status.in_(DRIVING),
        )
        .order_by(Trip.after_trip_id.is_not(None), Trip.matched_at.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def has_other_driving_trip(
    db: AsyncSession, driver_id: uuid.UUID, except_trip_id: uuid.UUID
) -> bool:
    stmt = select(Trip.id).where(
        Trip.driver_id == driver_id, Trip.id != except_trip_id, Trip.status.in_(DRIVING)
    )
    return (await db.execute(stmt.limit(1))).first() is not None


async def get_queued_trip(db: AsyncSession, driver_id: uuid.UUID) -> Trip | None:
    stmt = select(Trip).where(
        Trip.driver_id == driver_id,
        Trip.after_trip_id.is_not(None),
        Trip.status == TripStatus.DRIVER_ARRIVING,
    )
    return (await db.execute(stmt.limit(1))).scalar_one_or_none()


async def list_gps_logs(db: AsyncSession, trip_id: uuid.UUID) -> list[TripGpsLog]:
    stmt = (
        select(TripGpsLog)
        .where(TripGpsLog.trip_id == trip_id)
        .order_by(TripGpsLog.recorded_at.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def add_gps_log(
    db: AsyncSession, trip_id: uuid.UUID, lat: float, lng: float, recorded_at: datetime
) -> TripGpsLog:
    log = TripGpsLog(trip_id=trip_id, lat=lat, lng=lng, recorded_at=recorded_at)
    db.add(log)
    await db.flush()
    return log


def total_gps_distance_km(points: list[TripGpsLog]) -> Decimal:
    if not points:
        return Decimal("0.00")
    total_m = 0.0
    anchor = points[0]
    last = points[-1]
    for cur in points[1:]:
        step = _distance_m(anchor.lat, anchor.lng, cur.lat, cur.lng)
        if step >= settings.GPS_NOISE_M or (cur is last and step >= settings.GPS_NOISE_M / 2):
            total_m += step
            anchor = cur
    return Decimal(str(total_m / 1000)).quantize(Decimal("0.01"))


def _distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    d_lat, d_lng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lng / 2) ** 2
    return 2 * EARTH_RADIUS_KM * 1000 * asin(sqrt(a))


async def get_rating(db: AsyncSession, trip_id: uuid.UUID) -> TripRating | None:
    stmt = select(TripRating).where(TripRating.trip_id == trip_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def driver_rating_stats(db: AsyncSession, driver_id: uuid.UUID) -> tuple[Decimal, int]:
    row = (
        await db.execute(
            select(func.avg(TripRating.stars), func.count(TripRating.id)).where(
                TripRating.driver_id == driver_id
            )
        )
    ).one()
    average, total = row[0], int(row[1] or 0)
    if not total:
        return Decimal("0.00"), 0
    return Decimal(str(average)).quantize(Decimal("0.01")), total


async def count_active_trips_for_rider(
    db: AsyncSession, rider_id: uuid.UUID, statuses, *, scheduled_after=None
) -> int:
    from sqlalchemy import func, or_

    stmt = select(func.count(Trip.id)).where(
        Trip.rider_id == rider_id, Trip.status.in_(tuple(statuses))
    )
    if scheduled_after is not None:
        stmt = stmt.where(or_(Trip.scheduled_at.is_(None), Trip.scheduled_at <= scheduled_after))
    return int((await db.execute(stmt)).scalar_one())


async def count_upcoming_scheduled(db: AsyncSession, rider_id: uuid.UUID, now) -> int:
    from sqlalchemy import func

    stmt = select(func.count(Trip.id)).where(
        Trip.rider_id == rider_id, Trip.status == TripStatus.REQUESTED, Trip.scheduled_at > now
    )
    return int((await db.execute(stmt)).scalar_one())


async def count_driver_cancellations(db: AsyncSession, driver_id: uuid.UUID, since) -> int:
    from sqlalchemy import func

    from app.core.constants import TripActorType, TripEventType

    stmt = select(func.count(Trip.id)).where(
        Trip.driver_id == driver_id,
        Trip.status == TripStatus.CANCELLED_BY_DRIVER,
        Trip.matched_at >= since,
    )
    released = select(func.count(TripEvent.id)).where(
        TripEvent.event_type == TripEventType.MATCHING_RETRIED,
        TripEvent.actor_type == TripActorType.DRIVER,
        TripEvent.actor_id == driver_id,
        TripEvent.created_at >= since,
    )
    return int((await db.execute(stmt)).scalar_one()) + int(
        (await db.execute(released)).scalar_one()
    )
