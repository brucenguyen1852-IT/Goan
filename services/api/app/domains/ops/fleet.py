import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal, NamedTuple

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import OnlineStatus, TripStatus
from app.core.exceptions import NotFoundError
from app.core.geo import haversine_m
from app.core.pii import mask_name
from app.domains.ops import live
from app.domains.ops.schemas import (
    FleetDriverOut,
    FleetSnapshot,
    FleetTrack,
    FleetTripOut,
    FleetWaitingOut,
)
from app.domains.trips import errands, hourly
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from app.domains.trips.models import Trip
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User
from app.integrations.maps import AVG_CITY_SPEED_KMH, HaversineMapsProvider
from app.redis_client import DRIVER_SEEN_KEY

logger = logging.getLogger("goan.fleet")

Target = Literal["pickup", "stop", "dropoff"]


class Spot(NamedTuple):
    lat: float
    lng: float


async def _last_seen(redis: Redis, driver_ids: list[str]) -> dict[str, datetime]:
    if not driver_ids:
        return {}
    try:
        rows = await redis.hmget(DRIVER_SEEN_KEY, driver_ids)  # type: ignore[misc]
    except Exception as exc:
        logger.warning("fleet_read_failed kind=%s", type(exc).__name__)
        return {}
    return {
        d: datetime.fromtimestamp(int(raw), timezone.utc)
        for d, raw in zip(driver_ids, rows, strict=True)
        if raw
    }


def _parked(trip: Trip) -> bool:
    if trip.started_at is None:
        return trip.driver_arrived_at is not None
    if trip.service == hourly.HOURLY:
        return True
    return trip.errand_arrived_at is not None and trip.errand_left_at is None


async def snapshot(db: AsyncSession, redis: Redis) -> FleetSnapshot:
    now = datetime.now(timezone.utc)
    profiles = list(
        await db.scalars(
            select(DriverProfile).where(DriverProfile.online_status != OnlineStatus.OFFLINE)
        )
    )
    active = list(
        await db.scalars(
            select(Trip).where(Trip.status.in_(trips_repo.DRIVING)).order_by(Trip.matched_at)
        )
    )
    searching = await db.scalars(
        select(Trip)
        .where(Trip.status.in_((TripStatus.REQUESTED, TripStatus.MATCHING)))
        .order_by(Trip.requested_at)
    )
    waiting = [t for t in searching if not trips_service.is_future_scheduled(t, now)]
    current = {t.driver_id: t for t in active if t.driver_id and not t.queued}

    online = {p.user_id for p in profiles}
    rider_ids = {t.rider_id for t in waiting} | {
        t.rider_id for d, t in current.items() if d in online
    }
    names = {
        row.id: mask_name(row.full_name)
        for row in await db.execute(select(User.id, User.full_name).where(User.id.in_(rider_ids)))
    }

    ids = [str(p.user_id) for p in profiles]
    seen = await _last_seen(redis, ids)
    fixes = await live.last_fixes(redis, ids)

    drivers = []
    for p in profiles:
        key = str(p.user_id)
        fix = fixes.get(key)
        position_at = datetime.fromisoformat(fix["at"]) if fix else None
        signals = [s for s in (seen.get(key), position_at) if s]
        item = None
        if trip := current.get(p.user_id):
            item = FleetTripOut.model_validate(trip)
            item.rider_name_masked = names.get(trip.rider_id)
            item.parked = _parked(trip)
        drivers.append(
            FleetDriverOut(
                driver_id=p.user_id,
                full_name_masked=mask_name(p.user.full_name if p.user else None),
                online_status=p.online_status,
                lat=fix["lat"] if fix else p.current_lat,
                lng=fix["lng"] if fix else p.current_lng,
                rating_avg=p.rating_avg,
                total_trips=p.total_trips,
                current_trip_id=item.id if item else None,
                signal_at=max(signals, default=None),
                position_at=position_at,
                trip=item,
            )
        )

    queue = []
    for t in waiting:
        row = FleetWaitingOut.model_validate(t)
        row.rider_name_masked = names.get(t.rider_id)
        queue.append(row)

    return FleetSnapshot(
        taken_at=now,
        drivers_online=sum(1 for p in profiles if p.online_status is OnlineStatus.ONLINE),
        drivers_on_trip=sum(1 for p in profiles if p.online_status is OnlineStatus.ON_TRIP),
        trips_active=len(active),
        drivers=drivers,
        waiting=queue,
        signal_lost_after=settings.OPS_FLEET_SIGNAL_LOST_SECONDS,
    )


def _goal(trip: Trip) -> tuple[Target, Spot] | None:
    if trip.status in (TripStatus.MATCHED, TripStatus.DRIVER_ARRIVING):
        return "pickup", Spot(trip.pickup_lat, trip.pickup_lng)
    if (
        trip.service == errands.ERRAND
        and trip.errand_left_at is None
        and trip.stop_lat is not None
        and trip.stop_lng is not None
    ):
        return "stop", Spot(trip.stop_lat, trip.stop_lng)
    if trip.dropoff_lat is None or trip.dropoff_lng is None or trip.service == hourly.HOURLY:
        return None
    return "dropoff", Spot(trip.dropoff_lat, trip.dropoff_lng)


def _nearest(points: list[Spot], spot: Spot) -> int:
    return min(range(len(points)), key=lambda i: haversine_m(*spot, *points[i]))


def _planned(trip: Trip, target: Target) -> list[Spot]:
    points: list[Spot] = []
    for pair in (trip.route_polyline or "").split(";"):
        if not pair:
            continue
        lat, lng = pair.split(",")
        point = Spot(float(lat), float(lng))
        if not points or points[-1] != point:
            points.append(point)
    if points and trip.service == errands.ERRAND and trip.stop_lat and trip.stop_lng:
        turn = _nearest(points, Spot(trip.stop_lat, trip.stop_lng))
        points = points[: turn + 1] if target == "stop" else points[turn:]
    return points


async def track(db: AsyncSession, redis: Redis, driver_id: uuid.UUID) -> FleetTrack:
    profile = await users_repo.get_driver_profile_by_user(db, driver_id)
    if profile is None:
        raise NotFoundError("Không tìm thấy hồ sơ tài xế")
    out = FleetTrack(trail=await live.trail(redis, driver_id), route=[])
    trip = await trips_repo.get_driving_trip(db, driver_id)
    if trip is None or trip.queued or (aim := _goal(trip)) is None:
        return out
    out.target, goal = aim

    fix = (await live.last_fixes(redis, [str(driver_id)])).get(str(driver_id))
    if fix:
        spot = Spot(fix["lat"], fix["lng"])
    elif profile.current_lat is not None and profile.current_lng is not None:
        spot = Spot(profile.current_lat, profile.current_lng)
    else:
        return out

    on_board = trip.status not in (TripStatus.MATCHED, TripStatus.DRIVER_ARRIVING)
    points = _planned(trip, out.target) if on_board else []
    if len(points) > 2:
        ahead = points[_nearest(points, spot) + 1 :] or [goal]
        route = [spot, *ahead]
        km = trips_repo.total_gps_distance_km(route)  # type: ignore[arg-type]
        minutes = max(int((km / AVG_CITY_SPEED_KMH * Decimal(60)).to_integral_value()), 1)
    else:
        way = await HaversineMapsProvider().get_route(*spot, *goal)
        route, km, minutes = [spot, goal], way.distance_km, way.duration_minutes
    out.route, out.remaining_km, out.eta_minutes = [(p.lat, p.lng) for p in route], km, minutes
    return out
