import hashlib
import hmac
import logging
import math
import time
import uuid
from collections.abc import Awaitable, Collection
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import cast

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import (
    OnlineStatus,
    TripActorType,
    TripEventType,
    TripStatus,
    UserRole,
    UserStatus,
)
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.geo import haversine_km, haversine_m
from app.core.logging import log_event
from app.core.money import vnd
from app.core.timeutil import ensure_utc
from app.domains.chat import service as chat_service
from app.domains.notifications import service as notifications
from app.domains.partners import service as partners_service
from app.domains.pricing import service as pricing_service
from app.domains.promotions import service as promotions_service
from app.domains.safety.models import SafetyAlert
from app.domains.trips import events as trip_events
from app.domains.trips import hourly
from app.domains.trips import repository as trips_repo
from app.domains.trips.errands import ERRAND_NAMES
from app.domains.trips.models import Trip
from app.domains.trips.state_machine import assert_transition
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User
from app.redis_client import (
    DRIVER_CHAIN_READY_KEY,
    DRIVER_GEO_KEY,
    DRIVER_HOURLY_READY_KEY,
    TRIP_DECLINED_KEY,
    TRIP_LOCK_KEY,
    TRIP_OFFER_KEY,
    TRIP_WAVE_KEY,
)
from app.websocket.events import ServerEvent

logger = logging.getLogger("goan.matching")


@dataclass
class NearbyDriver:
    driver_id: uuid.UUID
    distance_km: Decimal
    after_current: bool = False


def needs_new_app(trip: Trip) -> bool:
    return trip.service == hourly.HOURLY or trip.errand_overnight


async def declare_hourly(redis: Redis, driver_id: uuid.UUID, able: bool) -> None:
    key = DRIVER_HOURLY_READY_KEY.format(driver_id=driver_id)
    if able:
        await redis.set(key, "1", ex=settings.HOURLY_READY_SECONDS)
    else:
        await redis.delete(key)


async def able_to_run(redis: Redis, trip: Trip, driver_ids: Collection[str]) -> set[str]:
    if not driver_ids or not needs_new_app(trip):
        return set(driver_ids)
    marks = await redis.mget([DRIVER_HOURLY_READY_KEY.format(driver_id=d) for d in driver_ids])
    return {d for d, mark in zip(driver_ids, marks, strict=True) if mark}


async def find_nearby_drivers(
    db: AsyncSession,
    redis: Redis,
    *,
    lat: float,
    lng: float,
    limit: int | None = None,
    dropoff_lat: float | None = None,
    dropoff_lng: float | None = None,
    exclude: Collection[str] = (),
    only: uuid.UUID | None = None,
    for_trip: Trip | None = None,
) -> list[NearbyDriver]:
    everyone = only is not None or (for_trip is not None and needs_new_app(for_trip))
    limit = limit or settings.MATCHING_OFFER_FANOUT
    for radius in settings.MATCHING_RADIUS_STEPS_KM:
        raw = await redis.geosearch(
            DRIVER_GEO_KEY,
            longitude=lng,
            latitude=lat,
            radius=radius,
            unit="km",
            sort="ASC",
            count=None if everyone else settings.MATCHING_CANDIDATE_POOL + len(exclude),
            withdist=True,
        )
        if not raw:
            continue
        candidates = {
            uuid.UUID(item[0]): Decimal(str(round(item[1], 2)))
            for item in raw
            if item[0] not in exclude and (only is None or item[0] == str(only))
        }
        if for_trip is not None:
            able = await able_to_run(redis, for_trip, [str(d) for d in candidates])
            candidates = {d: km for d, km in candidates.items() if str(d) in able}
        profiles = await users_repo.get_driver_profiles_by_user_ids(db, list(candidates))
        eligible = [
            NearbyDriver(driver_id=p.user_id, distance_km=candidates[p.user_id])
            for p in profiles
            if _is_eligible(p)
            and candidates[p.user_id] <= (p.pickup_radius_km or settings.PICKUP_RANGE_DEFAULT_KM)
            and fits_home_mode(p, dropoff_lat, dropoff_lng)
        ]
        if eligible:
            eligible.sort(key=lambda d: d.distance_km)
            return eligible[:limit]
    return []


async def drivers_on_map(
    db: AsyncSession, redis: Redis, *, lat: float, lng: float
) -> tuple[int, list[tuple[float, float]]]:
    limit_m = settings.DRIVER_MAP_RADIUS_KM * 1000
    raw = await redis.geosearch(
        DRIVER_GEO_KEY,
        longitude=lng,
        latitude=lat,
        radius=(limit_m + 2 * settings.DRIVER_MAP_CELL_M) / 1000,
        unit="km",
        sort="ASC",
        withdist=True,
    )
    ids = [uuid.UUID(item[0]) for item in raw]
    if not ids:
        return 0, []
    spots = [
        _blurred(p.user_id, p.current_lat, p.current_lng)
        for p in await users_repo.get_driver_profiles_by_user_ids(db, ids)
        if _is_eligible(p) and p.current_lat is not None and p.current_lng is not None
    ]
    away = sorted((haversine_m(lat, lng, *spot), spot) for spot in spots)
    inside = [spot for meters, spot in away if meters <= limit_m]
    return len(inside), inside[: settings.DRIVER_MAP_MAX_PINS]


def _blurred(driver_id: uuid.UUID, lat: float, lng: float) -> tuple[float, float]:
    step_lat = settings.DRIVER_MAP_CELL_M / 111_320
    row = math.floor(lat / step_lat)
    step_lng = step_lat / max(math.cos(math.radians(row * step_lat)), 0.1)
    col = math.floor(lng / step_lng)
    seed = hmac.new(
        settings.JWT_SECRET.encode(), f"map:{driver_id}:{row}:{col}".encode(), hashlib.sha256
    ).digest()
    a, b = seed[0] / 256, seed[1] / 256
    return round((row + a) * step_lat, 5), round((col + b) * step_lng, 5)


def fits_home_mode(
    profile: DriverProfile, dropoff_lat: float | None, dropoff_lng: float | None
) -> bool:
    if not profile.home_mode_radius_km or profile.home_lat is None or profile.home_lng is None:
        return True
    if dropoff_lat is None or dropoff_lng is None:
        return False
    return haversine_km(dropoff_lat, dropoff_lng, profile.home_lat, profile.home_lng) <= Decimal(
        profile.home_mode_radius_km
    )


def _is_eligible(profile: DriverProfile) -> bool:
    return profile.online_status is OnlineStatus.ONLINE and _in_good_standing(profile)


def _in_good_standing(profile: DriverProfile) -> bool:
    if profile.fraud_strikes >= settings.FRAUD_STRIKE_LOCK_THRESHOLD:
        return False
    return profile.user is None or profile.user.status is UserStatus.ACTIVE


ROAD_FACTOR = Decimal("1.3")


def _road_minutes(km: Decimal) -> Decimal:
    return km * ROAD_FACTOR / Decimal("25") * Decimal("60")


def _left_to_drive_km(profile: DriverProfile, running: Trip) -> Decimal | None:
    if running.dropoff_lat is None or running.dropoff_lng is None:
        return None
    if running.service == "errand" and running.errand_left_at is None:
        return None
    if running.service == hourly.HOURLY and running.settlement is None:
        return None
    if profile.current_lat is None or profile.current_lng is None:
        return None
    return haversine_km(
        profile.current_lat, profile.current_lng, running.dropoff_lat, running.dropoff_lng
    )


def _hop_km(running: Trip, trip: Trip) -> Decimal:
    return haversine_km(
        running.dropoff_lat or 0, running.dropoff_lng or 0, trip.pickup_lat, trip.pickup_lng
    )


async def chain_base(
    db: AsyncSession,
    redis: Redis,
    profile: DriverProfile,
    trip: Trip,
    *,
    within_km: Decimal | None = None,
) -> Trip | None:
    """Chuyến tài xế sắp trả khách mà `trip` có thể nối vào, hoặc None."""
    if not settings.CHAIN_ENABLED or profile.online_status is not OnlineStatus.ON_TRIP:
        return None
    if not _in_good_standing(profile) or profile.selfie_requested_at is not None:
        return None
    now = datetime.now(timezone.utc)
    if profile.next_selfie_check_at is not None and ensure_utc(profile.next_selfie_check_at) <= now:
        return None
    if not await redis.exists(DRIVER_CHAIN_READY_KEY.format(driver_id=profile.user_id)):
        return None
    rows = await db.scalars(
        select(Trip)
        .where(Trip.driver_id == profile.user_id, Trip.status.in_(trips_repo.DRIVING))
        .execution_options(populate_existing=True)
    )
    driving = list(rows)
    if len(driving) != 1 or driving[0].status is not TripStatus.IN_PROGRESS:
        return None
    running = driving[0]
    left = _left_to_drive_km(profile, running)
    if left is None or left > (within_km or settings.CHAIN_REMAINING_KM):
        return None
    reach = min(
        settings.CHAIN_PICKUP_KM,
        Decimal(profile.pickup_radius_km or settings.PICKUP_RANGE_DEFAULT_KM),
    )
    return running if _hop_km(running, trip) <= reach else None


async def find_chain_drivers(
    db: AsyncSession,
    redis: Redis,
    trip: Trip,
    *,
    exclude: Collection[str] = (),
    only: uuid.UUID | None = None,
) -> list[NearbyDriver]:
    if not settings.CHAIN_ENABLED:
        return []
    lat_span = float(settings.CHAIN_PICKUP_KM) / 110
    lng_span = lat_span / max(math.cos(math.radians(trip.pickup_lat)), 0.1)
    driver_ids = [
        d
        for d in await db.scalars(
            select(Trip.driver_id).where(
                Trip.status == TripStatus.IN_PROGRESS,
                Trip.driver_id.is_not(None),
                Trip.dropoff_lat.between(trip.pickup_lat - lat_span, trip.pickup_lat + lat_span),
                Trip.dropoff_lng.between(trip.pickup_lng - lng_span, trip.pickup_lng + lng_span),
            )
        )
        if d is not None and str(d) not in exclude and (only is None or d == only)
    ]
    able = await able_to_run(redis, trip, [str(d) for d in driver_ids])
    driver_ids = [d for d in driver_ids if str(d) in able]
    found = []
    for profile in await users_repo.get_driver_profiles_by_user_ids(db, driver_ids):
        if not fits_home_mode(profile, trip.dropoff_lat, trip.dropoff_lng):
            continue
        running = await chain_base(db, redis, profile, trip)
        if running is None:
            continue
        left = _left_to_drive_km(profile, running) or Decimal("0")
        extra = Decimal(settings.CHAIN_HANDOVER_MINUTES) / _road_minutes(Decimal("1"))
        km = (left + _hop_km(running, trip) + extra).quantize(Decimal("0.01"))
        found.append(NearbyDriver(profile.user_id, km, after_current=True))
    return found


async def start_matching(db: AsyncSession, redis: Redis, trip: Trip) -> list[NearbyDriver]:
    await trips_repo.lock_trip(db, trip)
    if trip.status not in {TripStatus.REQUESTED, TripStatus.MATCHING}:
        await db.commit()
        return []
    if trip.status is TripStatus.REQUESTED:
        assert_transition(trip.status, TripStatus.MATCHING)
        await trip_events.record(
            db,
            trip.id,
            TripEventType.MATCHING_STARTED,
            from_status=trip.status,
            to_status=TripStatus.MATCHING,
        )
        trip.status = TripStatus.MATCHING
    await _hold_for_wave(redis, trip)
    await db.commit()
    return await send_wave(db, redis, trip)


async def _hold_for_wave(redis: Redis, trip: Trip) -> None:
    await redis.delete(TRIP_OFFER_KEY.format(trip_id=trip.id))
    await redis.set(TRIP_WAVE_KEY.format(trip_id=trip.id), str(time.time()), ex=60)


def search_deadline(trip: Trip) -> datetime:
    base = ensure_utc(trip.requested_at) if trip.requested_at else datetime.now(timezone.utc)
    deadline = base + timedelta(seconds=settings.MATCHING_TIMEOUT_SECONDS)
    if trip.scheduled_at is not None:
        deadline = max(deadline, ensure_utc(trip.scheduled_at))
    return deadline


async def _members(redis: Redis, key: str) -> set[str]:
    return set(await cast(Awaitable[set[str]], redis.smembers(key)))


def offer_details(trip: Trip) -> dict:
    share = trip.driver_share_rate or settings.DRIVER_FARE_SHARE
    return {
        "driver_payout": str(vnd((trip.estimated_fare or Decimal("0")) * share)),
        "service": trip.service,
        "errand_type": trip.errand_type,
        "pay_with": trip.pay_with,
        "errand_note": trip.errand_note,
        "errand_overnight": trip.errand_overnight,
        "hire_minutes": trip.hire_minutes,
        "scheduled_at": ensure_utc(trip.scheduled_at).isoformat() if trip.scheduled_at else None,
        "stop": {"lat": trip.stop_lat, "lng": trip.stop_lng, "address": trip.stop_address}
        if trip.stop_lat is not None
        else None,
    }


async def _qr_owner(db: AsyncSession, trip: Trip) -> uuid.UUID | None:
    if trip.restaurant_partner_id is None:
        return None
    from app.domains.fraud import private_deals
    from app.domains.partners.models import Partner

    partner = await db.get(Partner, trip.restaurant_partner_id)
    owner = partner.created_by_driver_id if partner is not None else None
    if owner is not None and await private_deals.is_sidelined(db, owner):
        return None
    return owner


async def _first_choices(db: AsyncSession, trip: Trip) -> list[uuid.UUID]:
    ordered = [trip.preferred_driver_id, await _qr_owner(db, trip)]
    return list(dict.fromkeys(d for d in ordered if d is not None))


async def _own_driver_account(db: AsyncSession, trip: Trip) -> set[str]:
    rider = await db.get(User, trip.rider_id)
    if rider is None:
        return set()
    twin = await users_repo.get_user_by_phone(db, rider.phone, UserRole.DRIVER)
    return {str(twin.id)} if twin is not None else set()


async def send_wave(db: AsyncSession, redis: Redis, trip: Trip) -> list[NearbyDriver]:
    offer_key = TRIP_OFFER_KEY.format(trip_id=trip.id)
    ttl = max(int((search_deadline(trip) - datetime.now(timezone.utc)).total_seconds()), 0) + 60
    already = await _members(redis, offer_key)
    declined = await _members(redis, TRIP_DECLINED_KEY.format(trip_id=trip.id))

    own = await _own_driver_account(db, trip)

    async def nearby(only: uuid.UUID | None = None) -> list[NearbyDriver]:
        free = await find_nearby_drivers(
            db,
            redis,
            lat=trip.pickup_lat,
            lng=trip.pickup_lng,
            dropoff_lat=trip.dropoff_lat,
            dropoff_lng=trip.dropoff_lng,
            exclude=already | declined | own,
            only=only,
            for_trip=trip,
        )
        ending = await find_chain_drivers(
            db, redis, trip, exclude=already | declined | own, only=only
        )
        merged = sorted(free + ending, key=lambda d: d.distance_km)
        return merged[: settings.MATCHING_OFFER_FANOUT]

    drivers: list[NearbyDriver] = []
    firsts = await _first_choices(db, trip)
    if already <= {str(first) for first in firsts}:
        for first in firsts:
            drivers = await nearby(first)
            if drivers:
                break
    drivers = drivers or await nearby()
    await redis.set(TRIP_WAVE_KEY.format(trip_id=trip.id), str(time.time()), ex=ttl)
    if not drivers:
        return []

    await cast(Awaitable[int], redis.sadd(offer_key, *[str(d.driver_id) for d in drivers]))
    await redis.expire(offer_key, ttl)

    for after_current in (False, True):
        await notifications.notify_users(
            [d.driver_id for d in drivers if d.after_current is after_current],
            ServerEvent.TRIP_OFFER,
            trip_id=str(trip.id),
            pickup={"lat": trip.pickup_lat, "lng": trip.pickup_lng, "address": trip.pickup_address},
            dropoff={
                "lat": trip.dropoff_lat,
                "lng": trip.dropoff_lng,
                "address": trip.dropoff_address,
            },
            estimated_fare=str(trip.estimated_fare or 0),
            expires_in_sec=settings.MATCHING_OFFER_TTL_SECONDS,
            vehicle_model=trip.vehicle_model,
            vehicle_gearbox=trip.vehicle_gearbox,
            after_current=after_current,
            **offer_details(trip),
        )
    fare = f"{int(trip.estimated_fare or 0):,}".replace(",", ".")
    what = ERRAND_NAMES.get(trip.errand_type or "")
    title = f"Có việc đưa xe đi {what}" if what else "Có chuyến lái hộ mới"
    if trip.errand_overnight:
        title = "Có việc sạc xe qua đêm"
    elif trip.hire_minutes:
        title = f"Có khách thuê {trip.hire_minutes // 60} giờ"
    for d in drivers:
        km = f"{d.distance_km}".replace(".", ",")
        where = "Gần điểm bạn sắp trả khách" if d.after_current else f"Cách bạn {km} km"
        heading = "Có chuyến tiếp theo cho bạn" if d.after_current else title
        await notifications.push_soon(
            db,
            d.driver_id,
            title="Khách quen gọi lại bạn" if d.driver_id == trip.preferred_driver_id else heading,
            body=f"{where}, cước khoảng {fare}đ. Mở app để nhận.",
            data={"type": "trip_offer", "trip_id": str(trip.id)},
        )
    await trip_events.record(
        db,
        trip.id,
        TripEventType.OFFER_SENT,
        driver_count=len(drivers),
        nearest_km=str(drivers[0].distance_km),
    )
    await db.commit()
    log_event(logger, "trip_offers_sent", trip_id=str(trip.id), drivers=len(drivers))
    return drivers


async def decline_offer(redis: Redis, trip_id: uuid.UUID, driver_user_id: uuid.UUID) -> None:
    key = TRIP_DECLINED_KEY.format(trip_id=trip_id)
    await cast(Awaitable[int], redis.sadd(key, str(driver_user_id)))
    await redis.expire(key, 3600)


async def advance_searches(db: AsyncSession, redis: Redis) -> int:
    trips = (
        (await db.execute(select(Trip).where(Trip.status == TripStatus.MATCHING))).scalars().all()
    )
    now = datetime.now(timezone.utc)
    acted = 0
    for trip in trips:
        if now >= search_deadline(trip):
            await mark_no_driver_found(db, trip)
            acted += 1
            continue
        raw = await redis.get(TRIP_WAVE_KEY.format(trip_id=trip.id))
        waited = time.time() - float(raw) if raw else float("inf")
        offered = await _members(redis, TRIP_OFFER_KEY.format(trip_id=trip.id))
        declined = await _members(redis, TRIP_DECLINED_KEY.format(trip_id=trip.id))
        everyone_passed = bool(offered) and offered <= declined
        due = settings.MATCHING_OFFER_TTL_SECONDS if offered else 5
        if everyone_passed or waited >= due:
            if everyone_passed and waited < settings.MATCHING_SWEEP_SECONDS:
                continue
            await db.refresh(trip, attribute_names=["status"])
            if trip.status is not TripStatus.MATCHING:
                continue
            await send_wave(db, redis, trip)
            acted += 1
    return acted


async def release_by_driver(
    db: AsyncSession, redis: Redis, trip: Trip, driver_user_id: uuid.UUID, reason: str | None
) -> Trip:
    if not (reason or "").strip():
        raise AppError("Tài xế huỷ chuyến bắt buộc phải có lý do")
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver_user_id:
        raise PermissionDeniedError("Không có quyền huỷ chuyến này")
    return await _release(db, redis, trip, driver_user_id, reason or "", by_driver=True)


async def release_by_ops(
    db: AsyncSession, redis: Redis, trip: Trip, staff_id: uuid.UUID, reason: str
) -> Trip:
    from app.domains.trips import service as trips_service

    await trips_repo.lock_trip(db, trip)
    driver_id = trip.driver_id
    if driver_id is None or not trips_service.driver_not_met(trip):
        raise ConflictError("Chỉ đổi tài xế khi chuyến đã có tài xế và tài xế chưa tới điểm đón")
    await _release(db, redis, trip, driver_id, reason, by_driver=False, staff_id=staff_id)
    await notifications.notify_user(
        driver_id,
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=trip.status.value,
        driver_released=True,
    )
    await notifications.push_soon(
        db,
        driver_id,
        title="Tổng đài đã đổi tài xế",
        body="Chuyến vừa được chuyển cho tài xế khác. Bạn không bị tính là huỷ chuyến.",
        data={"type": "trip_status", "trip_id": str(trip.id)},
    )
    log_event(
        logger,
        "trip_released_by_ops",
        trip_id=str(trip.id),
        driver_id=str(driver_id),
        admin_id=str(staff_id),
    )
    return trip


async def _release(
    db: AsyncSession,
    redis: Redis,
    trip: Trip,
    driver_user_id: uuid.UUID,
    reason: str,
    *,
    by_driver: bool,
    staff_id: uuid.UUID | None = None,
) -> Trip:
    from app.domains.trips import service as trips_service

    previous = trip.status
    assert_transition(previous, TripStatus.MATCHING)
    met = staff_id is None and await trips_service.driver_made_real_progress(db, trip)

    await trips_service.free_driver(db, trip)
    await trip_events.record(
        db,
        trip.id,
        TripEventType.MATCHING_RETRIED,
        from_status=previous,
        to_status=TripStatus.MATCHING,
        actor_type=TripActorType.DRIVER
        if by_driver
        else TripActorType.ADMIN
        if staff_id
        else TripActorType.SYSTEM,
        actor_id=driver_user_id if by_driver else staff_id,
        reason=reason,
    )
    if by_driver:
        await trips_service.watch_driver_cancellation(db, trip, previous)
    if await db.scalar(
        select(SafetyAlert.id)
        .where(SafetyAlert.trip_id == trip.id, SafetyAlert.raised_by == driver_user_id)
        .limit(1)
    ):
        trip.share_token = None
    trip.status = TripStatus.MATCHING
    trip.driver_id = None
    trip.after_trip_id = None
    trip.matched_at = None
    trip.driver_to_pickup_distance_km = None
    trip.pickup_surcharge = Decimal("0")
    trip.pickup_surcharge_subsidized = Decimal("0")
    await partners_service.void_marketing_subsidy(db, trip.id)
    trip.requested_at = datetime.now(timezone.utc)
    rule = await pricing_service.rule_for_trip(db, trip)
    trip.estimated_fare = pricing_service.calculate_fare(
        distance_km=trip.distance_km or Decimal("0"),
        duration_minutes=trip.duration_minutes or 0,
        time_band=trip.time_band,
        rule=rule,
        driver_share_rate=trip.driver_share_rate,
    ).final_fare
    await promotions_service.resize(db, trip)
    await chat_service.leave_trip_conversation(db, trip_id=trip.id, user_id=driver_user_id)
    await _hold_for_wave(redis, trip)
    await db.commit()

    await redis.delete(TRIP_LOCK_KEY.format(trip_id=trip.id))
    await decline_offer(redis, trip.id, driver_user_id)
    if met:
        from app.domains.fraud import private_deals

        await private_deals.watch_called_off(redis, trip, driver_user_id)
    await notifications.notify_user(
        trip.rider_id,
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=trip.status.value,
        driver_released=True,
    )
    await notifications.push_soon(
        db,
        trip.rider_id,
        title="Đang tìm tài xế khác cho bạn",
        body="Tài xế vừa nhận không tới được. GoAn đang tìm người khác, bạn không cần đặt lại.",
        data={"type": "trip_status", "trip_id": str(trip.id)},
    )
    if by_driver:
        log_event(logger, "trip_released_by_driver", trip_id=str(trip.id))
    await start_matching(db, redis, trip)
    return trip


async def accept_offer(
    db: AsyncSession, redis: Redis, trip: Trip, driver_user_id: uuid.UUID
) -> Trip:
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id == driver_user_id and trip.status is TripStatus.DRIVER_ARRIVING:
        return trip
    if trip.status is not TripStatus.MATCHING:
        raise ConflictError("Chuyến không còn ở trạng thái đang tìm tài xế")

    offer_key = TRIP_OFFER_KEY.format(trip_id=trip.id)
    is_invited = await cast(Awaitable[bool], redis.sismember(offer_key, str(driver_user_id)))
    if not is_invited:
        raise PermissionDeniedError("Tài xế không nằm trong danh sách được mời chuyến này")
    if str(driver_user_id) in await _own_driver_account(db, trip):
        raise PermissionDeniedError("Không nhận được chuyến do chính bạn đặt")
    if not await able_to_run(redis, trip, [str(driver_user_id)]):
        raise ConflictError(
            "App của bạn là bản cũ, chưa chạy được chuyến này. Cập nhật app rồi nhận lại"
        )

    lock_key = TRIP_LOCK_KEY.format(trip_id=trip.id)
    acquired = await redis.set(
        lock_key, str(driver_user_id), nx=True, ex=settings.MATCHING_TIMEOUT_SECONDS
    )
    if not acquired:
        raise ConflictError("Chuyến đã được tài xế khác nhận")

    profile = await users_repo.lock_driver_profile(db, driver_user_id)
    if profile is None:
        await redis.delete(lock_key)
        raise NotFoundError("Không tìm thấy hồ sơ tài xế")
    running = await chain_base(db, redis, profile, trip, within_km=settings.CHAIN_ACCEPT_KM)
    if running is None and not _is_eligible(profile):
        await redis.delete(lock_key)
        raise PermissionDeniedError("Tài xế không đủ điều kiện nhận chuyến")

    assert_transition(trip.status, TripStatus.MATCHED)
    if profile.home_mode_radius_km:
        profile.home_mode_radius_km = None
    trip.driver_id = driver_user_id
    trip.status = TripStatus.MATCHED
    trip.matched_at = datetime.now(timezone.utc)
    trip.after_trip_id = running.id if running is not None else None

    if profile.current_lat is not None and profile.current_lng is not None:
        trip.driver_to_pickup_distance_km = (
            _hop_km(running, trip)
            if running is not None
            else haversine_km(
                profile.current_lat, profile.current_lng, trip.pickup_lat, trip.pickup_lng
            )
        )
        rule = await pricing_service.rule_for_trip(db, trip)
        estimate = pricing_service.calculate_fare(
            distance_km=trip.distance_km or Decimal("0"),
            duration_minutes=trip.duration_minutes or 0,
            time_band=trip.time_band,
            driver_to_pickup_distance_km=trip.driver_to_pickup_distance_km,
            rule=rule,
            driver_share_rate=trip.driver_share_rate,
        )
        trip.estimated_fare = estimate.final_fare
        trip.pickup_surcharge = estimate.pickup_surcharge
        await promotions_service.resize(db, trip)

    zone = await partners_service.find_new_zone_for_pickup(db, trip.pickup_lat, trip.pickup_lng)
    if zone is not None:
        subsidy = vnd(settings.NEW_ZONE_SUBSIDY_AMOUNT)
        trip.pickup_surcharge_subsidized = subsidy
        await partners_service.record_marketing_subsidy(db, trip, zone, subsidy)

    profile.online_status = OnlineStatus.ON_TRIP
    await db.flush()

    assert_transition(trip.status, TripStatus.DRIVER_ARRIVING)
    await trip_events.record(
        db,
        trip.id,
        TripEventType.DRIVER_ACCEPTED,
        from_status=TripStatus.MATCHED,
        to_status=TripStatus.DRIVER_ARRIVING,
        actor_type=TripActorType.DRIVER,
        actor_id=driver_user_id,
        driver_to_pickup_km=str(trip.driver_to_pickup_distance_km or ""),
        after_current=running is not None,
    )
    trip.status = TripStatus.DRIVER_ARRIVING
    await db.commit()
    await redis.delete(offer_key)

    eta_minutes = (
        queued_eta_minutes(profile, running, trip)
        if running is not None
        else _eta_minutes(trip.driver_to_pickup_distance_km)
    )
    await notifications.notify_user(
        trip.rider_id,
        ServerEvent.TRIP_MATCHED,
        trip_id=str(trip.id),
        driver={
            "id": str(profile.user_id),
            "name": profile.user.full_name if profile.user else None,
            "phone": profile.user.phone if profile.user else None,
            "rating": str(profile.rating_avg),
            "avatar": profile.user.avatar_url if profile.user else None,
        },
        eta_minutes=eta_minutes,
        queued=running is not None,
    )
    await chat_service.get_or_create_trip_conversation(
        db, trip_id=trip.id, rider_id=trip.rider_id, driver_id=driver_user_id
    )
    name = profile.user.full_name if profile.user else "Tài xế"
    await notifications.push_soon(
        db,
        trip.rider_id,
        title="Đã có tài xế nhận chuyến",
        body=f"{name} sắp trả khách gần bạn rồi tới đón, khoảng {eta_minutes} phút nữa."
        if running is not None
        else f"{name} đang tới điểm đón, khoảng {eta_minutes} phút nữa.",
        data={"type": "trip_status", "trip_id": str(trip.id)},
    )
    log_event(logger, "trip_matched", trip_id=str(trip.id), driver_id=str(driver_user_id))
    return trip


def _eta_minutes(distance_km: Decimal | None) -> int:
    if not distance_km:
        return 5
    return max(int(Decimal(distance_km) / Decimal("25") * Decimal("60")), 1)


def queued_eta_minutes(profile: DriverProfile, running: Trip, trip: Trip) -> int:
    left = _left_to_drive_km(profile, running) or Decimal("0")
    minutes = _road_minutes(left + _hop_km(running, trip)) + settings.CHAIN_HANDOVER_MINUTES
    return max(int(minutes), 1)


async def wake_next(db: AsyncSession, redis: Redis, driver_id: uuid.UUID) -> Trip | None:
    """Chuyến trước đã xong thì chuyến đang giữ chỗ bắt đầu tính là tài xế tới đón."""
    trip = await trips_repo.get_queued_trip(db, driver_id)
    if trip is None:
        return None
    await trips_repo.lock_trip(db, trip)
    if not trip.queued or trip.driver_id != driver_id or trip.after_trip_id is None:
        await db.commit()
        return None
    profile = await users_repo.lock_driver_profile(db, driver_id)
    if (
        profile is None
        or profile.online_status is OnlineStatus.OFFLINE
        or not _in_good_standing(profile)
    ):
        return await _drop_queued(db, redis, trip, driver_id, "Tài xế không còn nhận chuyến")
    running = await db.get(Trip, trip.after_trip_id, populate_existing=True)
    if running is not None and running.status in trips_repo.DRIVING:
        held_since = ensure_utc(trip.matched_at) or datetime.now(timezone.utc)
        waited = datetime.now(timezone.utc) - held_since
        if waited < timedelta(minutes=settings.CHAIN_MAX_WAIT_MINUTES):
            await db.commit()
            return None
        return await _drop_queued(db, redis, trip, driver_id, "Chuyến trước kéo dài quá lâu")
    trip.after_trip_id = None
    trip.matched_at = datetime.now(timezone.utc)
    await db.commit()
    await notifications.notify_users(
        [trip.rider_id, driver_id],
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=trip.status.value,
    )
    await notifications.push_soon(
        db,
        trip.rider_id,
        title="Tài xế đang tới đón bạn",
        body="Tài xế vừa xong chuyến trước. Mở app để xem tài xế đang ở đâu.",
        data={"type": "trip_status", "trip_id": str(trip.id)},
    )
    log_event(logger, "trip_chain_started", trip_id=str(trip.id), driver_id=str(driver_id))
    return trip


async def _drop_queued(
    db: AsyncSession, redis: Redis, trip: Trip, driver_id: uuid.UUID, reason: str
) -> Trip:
    released = await _release(db, redis, trip, driver_id, reason, by_driver=False)
    await notifications.notify_user(
        driver_id,
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=trip.status.value,
        driver_released=True,
    )
    log_event(logger, "trip_chain_dropped", trip_id=str(trip.id), driver_id=str(driver_id))
    return released


async def sweep_queued(db: AsyncSession, redis: Redis) -> int:
    driver_ids = await db.scalars(
        select(Trip.driver_id).where(
            Trip.status == TripStatus.DRIVER_ARRIVING,
            Trip.after_trip_id.is_not(None),
            Trip.driver_id.is_not(None),
        )
    )
    woken = 0
    for driver_id in list(driver_ids):
        if driver_id is not None and await wake_next(db, redis, driver_id) is not None:
            woken += 1
    return woken


async def mark_no_driver_found(db: AsyncSession, trip: Trip) -> Trip:
    await trips_repo.lock_trip(db, trip)
    if trip.status is not TripStatus.MATCHING:
        await db.commit()
    else:
        assert_transition(trip.status, TripStatus.NO_DRIVER_FOUND)
        await trip_events.record(
            db,
            trip.id,
            TripEventType.NO_DRIVER_FOUND,
            from_status=trip.status,
            to_status=TripStatus.NO_DRIVER_FOUND,
            radius_steps_km=settings.MATCHING_RADIUS_STEPS_KM,
        )
        trip.status = TripStatus.NO_DRIVER_FOUND
        await promotions_service.let_go(db, trip)
        await db.commit()
        await notifications.notify_user(
            trip.rider_id,
            ServerEvent.TRIP_STATUS_CHANGED,
            trip_id=str(trip.id),
            status=trip.status.value,
        )
        log_event(logger, "trip_no_driver_found", trip_id=str(trip.id))
    return trip


async def expire_stale_matching_trips(db: AsyncSession) -> int:
    now = datetime.now(timezone.utc)
    rows = (await db.execute(select(Trip).where(Trip.status == TripStatus.MATCHING))).scalars()
    trips = [t for t in rows if now >= search_deadline(t)]
    for trip in trips:
        await mark_no_driver_found(db, trip)
    return len(trips)


async def retry_matching(db: AsyncSession, redis: Redis, trip: Trip, rider_id: uuid.UUID) -> Trip:
    if trip.rider_id != rider_id:
        raise PermissionDeniedError("Chỉ khách của chuyến mới được tìm lại tài xế")
    await trips_repo.lock_trip(db, trip)
    if trip.status is not TripStatus.NO_DRIVER_FOUND:
        raise ConflictError("Chỉ tìm lại được khi chuyến đang ở trạng thái không tìm thấy tài xế")
    await promotions_service.hold_again(db, trip)

    await redis.delete(TRIP_DECLINED_KEY.format(trip_id=trip.id))
    await trip_events.record(
        db,
        trip.id,
        TripEventType.MATCHING_RETRIED,
        from_status=trip.status,
        to_status=TripStatus.MATCHING,
        actor_type=TripActorType.RIDER,
        actor_id=rider_id,
    )
    assert_transition(trip.status, TripStatus.MATCHING)
    trip.status = TripStatus.MATCHING
    trip.requested_at = datetime.now(timezone.utc)
    await _hold_for_wave(redis, trip)
    await db.commit()

    await start_matching(db, redis, trip)
    return trip


async def assign_driver_manually(
    db: AsyncSession,
    redis: Redis,
    trip: Trip,
    driver_user_id: uuid.UUID,
    admin_id: uuid.UUID,
    reason: str,
) -> Trip:
    await trips_repo.lock_trip(db, trip)
    if trip.status not in {TripStatus.MATCHING, TripStatus.NO_DRIVER_FOUND}:
        raise ConflictError("Chỉ gán tài xế khi chuyến đang tìm hoặc không tìm được tài xế")

    profile = await users_repo.lock_driver_profile(db, driver_user_id)
    if profile is None:
        raise NotFoundError("Không tìm thấy hồ sơ tài xế")
    if not _is_eligible(profile):
        raise ConflictError(
            "Tài xế không đủ điều kiện nhận chuyến (đang bận, đã tắt ca, hoặc bị hạn chế)"
        )
    if not await able_to_run(redis, trip, [str(driver_user_id)]):
        raise ConflictError(
            "App của tài xế này là bản cũ, chưa chạy được chuyến thuê theo giờ và sạc qua đêm. "
            "Nhờ tài xế cập nhật rồi mở lại app, hoặc chọn người khác"
        )

    if trip.status is TripStatus.NO_DRIVER_FOUND:
        await promotions_service.hold_again(db, trip, by_staff=True)
        assert_transition(trip.status, TripStatus.MATCHING)
        trip.status = TripStatus.MATCHING

    await redis.set(
        TRIP_LOCK_KEY.format(trip_id=trip.id),
        str(driver_user_id),
        ex=settings.MATCHING_TIMEOUT_SECONDS,
    )
    assert_transition(trip.status, TripStatus.MATCHED)
    trip.driver_id = driver_user_id
    trip.status = TripStatus.MATCHED
    trip.matched_at = datetime.now(timezone.utc)
    profile.online_status = OnlineStatus.ON_TRIP
    await db.flush()

    await trip_events.record(
        db,
        trip.id,
        TripEventType.DRIVER_ASSIGNED_MANUALLY,
        from_status=TripStatus.MATCHING,
        to_status=TripStatus.DRIVER_ARRIVING,
        actor_type=TripActorType.ADMIN,
        actor_id=admin_id,
        driver_id=str(driver_user_id),
        reason=reason,
    )
    assert_transition(trip.status, TripStatus.DRIVER_ARRIVING)
    trip.status = TripStatus.DRIVER_ARRIVING
    await db.commit()

    await chat_service.get_or_create_trip_conversation(
        db, trip_id=trip.id, rider_id=trip.rider_id, driver_id=driver_user_id
    )
    await notifications.notify_users(
        [trip.rider_id, driver_user_id],
        ServerEvent.TRIP_MATCHED,
        trip_id=str(trip.id),
        driver={
            "id": str(driver_user_id),
            "name": profile.user.full_name if profile.user else None,
        },
        assigned_by_ops=True,
    )
    log_event(
        logger,
        "trip_driver_assigned_manually",
        trip_id=str(trip.id),
        driver_id=str(driver_user_id),
        admin_id=str(admin_id),
        reason=reason,
    )
    return trip
