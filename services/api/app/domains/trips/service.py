import contextlib
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import (
    SETTLED_TRIP_STATUSES,
    FraudType,
    OnlineStatus,
    PartnerType,
    PaymentMethod,
    TimeBand,
    TripActorType,
    TripEventType,
    TripStatus,
    UserRole,
)
from app.core.exceptions import (
    AppError,
    ConflictError,
    FarFromDropoffError,
    NotFoundError,
    PermissionDeniedError,
)
from app.core.geo import haversine_km, haversine_m
from app.core.logging import log_event
from app.core.money import vnd
from app.core.security import generate_qr_token
from app.core.timeutil import ensure_utc
from app.domains.escrow import service as escrow_service
from app.domains.fraud import guards as fraud_guards
from app.domains.fraud import private_deals
from app.domains.fraud import service as fraud_service
from app.domains.iam.models import StaffUser
from app.domains.loyalty import service as loyalty_service
from app.domains.notifications import service as notifications
from app.domains.ops import live
from app.domains.partners import service as partners_service
from app.domains.partners.invoice import get_invoice_service
from app.domains.payments import service as payments_service
from app.domains.pricing import service as pricing_service
from app.domains.pricing.schemas import FareBreakdown
from app.domains.trips import errands, hourly, live_card
from app.domains.trips import events as trip_events
from app.domains.trips import repository as trips_repo
from app.domains.trips.models import Trip, TripRating
from app.domains.trips.schemas import TripContactOut, TripCreate
from app.domains.trips.state_machine import assert_transition
from app.domains.users import service as users_service
from app.domains.users.models import DriverProfile, User
from app.integrations.maps import RouteResult, get_maps_provider
from app.redis_client import get_redis
from app.websocket.events import ServerEvent

logger = logging.getLogger("goan.trips")

_TIMESTAMP_FIELD = {
    TripStatus.MATCHED: "matched_at",
    TripStatus.IN_PROGRESS: "started_at",
    TripStatus.COMPLETED: "completed_at",
    TripStatus.CANCELLED_BY_RIDER: "cancelled_at",
    TripStatus.CANCELLED_BY_DRIVER: "cancelled_at",
}


@dataclass
class CompleteResult:
    trip: Trip
    fare: FareBreakdown
    driver_actual_payout: Decimal
    escrow_deducted: Decimal
    route_deviation_detected: bool


async def _set_status(
    db: AsyncSession,
    trip: Trip,
    target: TripStatus,
    *,
    event: TripEventType,
    actor_type: TripActorType = TripActorType.SYSTEM,
    actor_id: uuid.UUID | None = None,
    **payload: object,
) -> Trip:
    previous = trip.status
    assert_transition(previous, target)
    trip.status = target
    field = _TIMESTAMP_FIELD.get(target)
    if field and getattr(trip, field) is None:
        setattr(trip, field, datetime.now(timezone.utc))
    await trip_events.record(
        db,
        trip.id,
        event,
        from_status=previous,
        to_status=target,
        actor_type=actor_type,
        actor_id=actor_id,
        **payload,
    )
    await db.flush()
    return trip


PUSH_TEXT = {
    TripStatus.DRIVER_ARRIVING: ("rider", "Đã có tài xế", "Tài xế đang tới điểm đón của bạn."),
    TripStatus.NO_DRIVER_FOUND: (
        "rider",
        "Chưa tìm được tài xế",
        "Bạn có thể thử đặt lại sau ít phút.",
    ),
    TripStatus.CANCELLED_BY_DRIVER: (
        "rider",
        "Tài xế đã huỷ chuyến",
        "Mở app để đặt lại chuyến khác.",
    ),
    TripStatus.CANCELLED_BY_RIDER: (
        "driver",
        "Khách đã huỷ chuyến",
        "Bạn có thể tiếp tục nhận chuyến khác.",
    ),
}


async def _notify_status(trip: Trip, db: AsyncSession | None = None) -> None:
    targets = [trip.rider_id] + ([trip.driver_id] if trip.driver_id else [])
    await notifications.notify_users(
        targets, ServerEvent.TRIP_STATUS_CHANGED, trip_id=str(trip.id), status=trip.status.value
    )
    text = PUSH_TEXT.get(trip.status)
    if db is not None and text:
        who, title, body = text
        target = trip.rider_id if who == "rider" else trip.driver_id
        if target:
            await notifications.push_soon(
                db,
                target,
                title=title,
                body=body,
                data={"type": "trip_status", "trip_id": str(trip.id)},
            )


def assert_not_queued(trip: Trip) -> None:
    if trip.queued:
        raise ConflictError("Xong chuyến đang chạy rồi mới bắt đầu đón khách này")


async def free_driver(db: AsyncSession, trip: Trip) -> None:
    from app.domains.users import repository as users_repo

    if trip.driver_id is None:
        return
    profile = await users_repo.lock_driver_profile(db, trip.driver_id)
    if (
        profile is not None
        and profile.online_status is OnlineStatus.ON_TRIP
        and not await trips_repo.has_other_driving_trip(db, trip.driver_id, trip.id)
    ):
        profile.online_status = OnlineStatus.ONLINE


ACTIVE_TRIP_STATUSES = frozenset(
    {
        TripStatus.REQUESTED,
        TripStatus.MATCHING,
        TripStatus.MATCHED,
        TripStatus.DRIVER_ARRIVING,
        TripStatus.QR_VERIFIED,
        TripStatus.IN_PROGRESS,
    }
)


def _since(points: list, moment: datetime | None) -> list:
    if moment is None:
        return list(points)
    moment = ensure_utc(moment)
    return [p for p in points if ensure_utc(p.recorded_at) >= moment]


def _before(points: list, moment: datetime | None) -> list:
    if moment is None:
        return []
    moment = ensure_utc(moment)
    return [p for p in points if ensure_utc(p.recorded_at) < moment]


async def _latest_driver_position(
    db: AsyncSession, trip: Trip, profile: DriverProfile | None
) -> tuple[float, float] | None:
    last = await trips_repo.last_gps_log(db, trip.id, since=trip.matched_at)
    if last is not None:
        age = datetime.now(timezone.utc) - ensure_utc(last.recorded_at)
        if age <= timedelta(seconds=settings.DRIVER_POSITION_MAX_AGE_SECONDS):
            return last.lat, last.lng
    if profile is not None and profile.current_lat is not None and profile.current_lng is not None:
        return profile.current_lat, profile.current_lng
    return None


async def create_trip(
    db: AsyncSession, rider: User, payload: TripCreate
) -> tuple[Trip, FareBreakdown]:
    if payload.idempotency_key:
        existing = await trips_repo.get_trip_by_idempotency_key(db, payload.idempotency_key)
        if existing is not None:
            if existing.rider_id != rider.id:
                raise ConflictError("Mã yêu cầu đã được dùng, vui lòng thử lại")
            return existing, await _rebuild_estimate(db, existing)

    await db.execute(select(User.id).where(User.id == rider.id).with_for_update(key_share=True))
    now = datetime.now(timezone.utc)
    lead = timedelta(minutes=settings.SCHEDULE_DISPATCH_LEAD_MINUTES)
    scheduled_at = ensure_utc(payload.scheduled_at) if payload.scheduled_at else None
    if scheduled_at is not None:
        if scheduled_at < now + timedelta(minutes=settings.SCHEDULE_MIN_LEAD_MINUTES):
            raise AppError(
                f"Hẹn giờ cần sau ít nhất {settings.SCHEDULE_MIN_LEAD_MINUTES} phút. Gần hơn thì chọn Đi ngay"
            )
        if scheduled_at > now + timedelta(days=settings.SCHEDULE_MAX_DAYS):
            raise AppError(f"Chỉ hẹn trước tối đa {settings.SCHEDULE_MAX_DAYS} ngày")
        limit = (await loyalty_service.rank_of(db, rider.id)).tier.scheduled_trips
        if await trips_repo.count_upcoming_scheduled(db, rider.id, now) >= limit:
            raise ConflictError(f"Bạn đã có {limit} chuyến hẹn. Huỷ bớt rồi hẹn thêm")
    else:
        active = await trips_repo.count_active_trips_for_rider(
            db, rider.id, ACTIVE_TRIP_STATUSES, scheduled_after=now + lead
        )
        if active and await _ending_ride(db, rider, payload) is not None:
            active -= 1
        if active >= settings.RIDER_MAX_ACTIVE_TRIPS:
            raise ConflictError(
                "Bạn đang có một chuyến chưa xong. Hoàn tất hoặc huỷ chuyến đó trước"
            )

    if payload.errand is not None and payload.hourly is not None:
        raise AppError("Mỗi lần đặt chỉ chọn một dịch vụ")
    overnight = payload.errand is not None and payload.errand.overnight
    key_spot = ((payload.errand.key_spot if payload.errand else None) or "").strip()
    if payload.errand is not None:
        if overnight and payload.errand.type != "charging":
            raise AppError("Chỉ sạc điện mới đặt qua đêm được")
        if overnight and len(key_spot) < 3:
            raise AppError("Ghi chỗ tài xế để chìa khoá khi trả xe")
        errands.assert_open_at(scheduled_at or now, overnight)
        if payload.promo_code:
            raise AppError("Mã ưu đãi chưa áp dụng cho dịch vụ đưa xe đi việc")

    pickup_lat, pickup_lng = payload.pickup.lat, payload.pickup.lng
    pickup_address = payload.pickup_address
    restaurant_partner_id: uuid.UUID | None = None

    if payload.restaurant_partner_qr_token:
        partner = await partners_service.get_partner_by_qr(db, payload.restaurant_partner_qr_token)
        wanted = PartnerType.GARAGE if payload.errand else PartnerType.RESTAURANT
        if partner.type is wanted:
            restaurant_partner_id = partner.id
        if (
            partner.type is PartnerType.RESTAURANT
            and payload.errand is None
            and partner.lat is not None
            and partner.lng is not None
        ):
            pickup_lat, pickup_lng = partner.lat, partner.lng
            pickup_address = pickup_address or partner.address

    preferred_driver_id: uuid.UUID | None = None
    if payload.rebook_trip_id is not None:
        old = await trips_repo.get_trip(db, payload.rebook_trip_id)
        if (
            old is None
            or old.rider_id != rider.id
            or (
                old.status not in SETTLED_TRIP_STATUSES
                and await _ending_ride(db, rider, payload) is None
            )
        ):
            raise NotFoundError("Không tìm thấy chuyến cũ để gọi lại tài xế")
        preferred_driver_id = old.driver_id

    requested_at = datetime.now(timezone.utc)
    time_band = await pricing_service.resolve_time_band_db(db, scheduled_at or requested_at)
    rule = await pricing_service.get_fare_rule(db, time_band, at=scheduled_at or requested_at)

    dropoff_lat, dropoff_lng = payload.dropoff.lat, payload.dropoff.lng
    dropoff_address = payload.dropoff_address
    route: RouteResult | errands.ErrandRoute
    hourly_tariff: dict | None = None
    if payload.errand is not None:
        dropoff_lat, dropoff_lng, dropoff_address = pickup_lat, pickup_lng, pickup_address
        time_band = TimeBand.NORMAL
        rule = errands.current_rule(overnight)
        route = await errands.plan_route(
            pickup_lat, pickup_lng, payload.errand.stop.lat, payload.errand.stop.lng
        )
    elif payload.hourly is not None:
        if payload.dropoff == payload.pickup:
            dropoff_lat, dropoff_lng, dropoff_address = pickup_lat, pickup_lng, pickup_address
        hourly.assert_end_near(pickup_lat, pickup_lng, dropoff_lat, dropoff_lng)
        hourly_tariff = hourly.tariff_for(payload.hourly.minutes, time_band)
        rule = pricing_service.hourly_rule(hourly_tariff)
        route = RouteResult(Decimal("0"), payload.hourly.minutes, "")
    else:
        route = await get_maps_provider().get_route(
            pickup_lat, pickup_lng, dropoff_lat, dropoff_lng
        )
    breakdown = pricing_service.calculate_fare(
        distance_km=route.distance_km,
        duration_minutes=route.duration_minutes,
        time_band=time_band,
        rule=rule,
    )

    trip = Trip(
        rider_id=rider.id,
        status=TripStatus.REQUESTED,
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        pickup_address=pickup_address,
        dropoff_lat=dropoff_lat,
        dropoff_lng=dropoff_lng,
        dropoff_address=dropoff_address,
        driver_share_rate=settings.DRIVER_FARE_SHARE,
        time_band=time_band,
        fare_table_id=rule.table_id,
        estimated_fare=breakdown.final_fare,
        distance_km=route.distance_km if hourly_tariff is None else None,
        duration_minutes=route.duration_minutes,
        optimal_distance_km=route.distance_km if hourly_tariff is None else None,
        route_polyline=route.polyline or None,
        requested_at=requested_at,
        restaurant_partner_id=restaurant_partner_id,
        preferred_driver_id=preferred_driver_id,
        idempotency_key=payload.idempotency_key,
        scheduled_at=scheduled_at,
        pay_with=payload.pay_with,
    )
    if payload.errand is not None:
        trip.service = errands.ERRAND
        trip.errand_type = payload.errand.type
        trip.errand_note = (payload.errand.note or "").strip() or None
        trip.errand_tariff = errands.current_tariff(overnight)
        trip.errand_overnight = overnight
        trip.key_spot = key_spot if overnight else None
        trip.stop_lat, trip.stop_lng = payload.errand.stop.lat, payload.errand.stop.lng
        trip.stop_address = payload.errand.stop_address
    if payload.hourly is not None:
        trip.service = hourly.HOURLY
        trip.hourly_tariff = hourly_tariff
        trip.errand_note = (payload.hourly.note or "").strip() or None
    v = payload.vehicle
    if v is not None:
        trip.vehicle_model, trip.vehicle_plate, trip.vehicle_gearbox = (
            v.model.strip(),
            v.plate.strip().upper(),
            v.gearbox,
        )
    elif rider.vehicle_model:
        trip.vehicle_model, trip.vehicle_plate, trip.vehicle_gearbox = (
            rider.vehicle_model,
            rider.vehicle_plate,
            rider.vehicle_gearbox,
        )
    if payload.passenger_phone and payload.passenger_phone != rider.phone:
        trip.passenger_name = payload.passenger_name
        trip.passenger_phone = payload.passenger_phone
        trip.passenger_pin = f"{secrets.randbelow(10000):04d}"
    db.add(trip)
    await db.flush()
    if payload.promo_code:
        from app.domains.promotions import service as promotions_service

        await promotions_service.reserve(db, rider, trip, payload.promo_code)
    await trip_events.record(
        db,
        trip.id,
        TripEventType.CREATED,
        to_status=TripStatus.REQUESTED,
        actor_type=TripActorType.RIDER,
        actor_id=rider.id,
        estimated_fare=str(breakdown.final_fare),
        pickup_address=pickup_address,
        dropoff_address=dropoff_address,
    )
    await db.commit()
    await db.refresh(trip)
    if trip.passenger_phone:
        try:
            from app.domains.safety import service as safety_service

            await safety_service.notify_passenger_booked(db, trip, rider)
        except Exception:
            logger.exception("passenger_sms_failed")
    log_event(
        logger,
        "trip_created",
        trip_id=str(trip.id),
        rider_id=str(rider.id),
        time_band=time_band.value,
        estimated_fare=str(breakdown.final_fare),
    )
    return trip, breakdown


async def _ending_ride(db: AsyncSession, rider: User, payload: TripCreate) -> Trip | None:
    if payload.errand is None or not payload.errand.overnight or payload.rebook_trip_id is None:
        return None
    old = await trips_repo.get_trip(db, payload.rebook_trip_id)
    if old is None or old.rider_id != rider.id or old.amount_due is None:
        return None
    return old if old.status is TripStatus.IN_PROGRESS else None


async def _rebuild_estimate(db: AsyncSession, trip: Trip) -> FareBreakdown:
    rule = await pricing_service.rule_for_trip(db, trip)
    return pricing_service.calculate_fare(
        distance_km=_billed_km(trip),
        duration_minutes=trip.duration_minutes or 0,
        time_band=trip.time_band,
        driver_to_pickup_distance_km=trip.driver_to_pickup_distance_km,
        rule=rule,
        driver_share_rate=trip.driver_share_rate,
    )


def _extra_fee(trip: Trip, used_minutes: int) -> Decimal:
    return trip.waiting_fee + trip.errand_wait_fee + hourly.overtime_fee(trip, used_minutes)


def _billed_km(trip: Trip) -> Decimal:
    km = trip.optimal_distance_km if trip.service == errands.ERRAND else trip.distance_km
    return km or Decimal("0")


async def get_trip_for_user(db: AsyncSession, trip_id: uuid.UUID, user: User) -> Trip:
    trip = await trips_repo.get_trip(db, trip_id)
    if trip is None:
        raise NotFoundError("Không tìm thấy chuyến")
    if user.role is not UserRole.ADMIN and user.id not in {trip.rider_id, trip.driver_id}:
        raise PermissionDeniedError("Không có quyền với chuyến này")
    return trip


async def _assert_driver_at_pickup(
    db: AsyncSession, trip: Trip, profile: DriverProfile
) -> tuple[float, float] | None:
    if not settings.QR_REQUIRE_DRIVER_NEAR_PICKUP:
        return None
    pos = await _latest_driver_position(db, trip, profile)
    if pos is None:
        raise ConflictError("Chưa có vị trí của tài xế. Nhờ tài xế bật định vị rồi thử lại")
    gap = haversine_m(pos[0], pos[1], trip.pickup_lat, trip.pickup_lng)
    if gap > settings.QR_PICKUP_RADIUS_M:
        log_event(logger, "qr_driver_far_from_pickup", trip_id=str(trip.id), gap_m=str(int(gap)))
        raise ConflictError(f"Tài xế đang cách điểm đón {int(gap)}m. Chỉ bắt đầu khi đã gặp tài xế")
    return pos


def waiting_minutes_for(trip: Trip, started: datetime) -> int:
    if trip.driver_arrived_at is None:
        return 0
    waited = int((ensure_utc(started) - ensure_utc(trip.driver_arrived_at)).total_seconds() // 60)
    billable = waited - settings.WAIT_FREE_MINUTES
    return max(0, min(billable, settings.WAIT_MAX_BILLABLE_MINUTES))


async def _begin_ride(
    db: AsyncSession,
    trip: Trip,
    profile: DriverProfile,
    actor_type: TripActorType,
    actor_id: uuid.UUID,
    event: TripEventType,
) -> None:
    await _set_status(
        db, trip, TripStatus.QR_VERIFIED, event=event, actor_type=actor_type, actor_id=actor_id
    )
    await _set_status(
        db,
        trip,
        TripStatus.IN_PROGRESS,
        event=event,
        actor_type=actor_type,
        actor_id=actor_id,
        waiting_minutes=trip.waiting_minutes,
        waiting_fee=str(trip.waiting_fee),
    )
    profile.online_status = OnlineStatus.ON_TRIP
    await db.commit()
    await _notify_status(trip)


def assert_met(trip: Trip) -> None:
    if trip.qr_verified_at is None:
        raise ConflictError(
            "Nhập đúng mã 4 số của người đi trước, rồi mới làm bước này"
            if trip.passenger_phone
            else "Khách quét đúng mã trước, rồi mới làm bước này"
        )


async def start_when_ready(
    db: AsyncSession,
    trip: Trip,
    actor_type: TripActorType,
    actor_id: uuid.UUID,
    event: TripEventType,
) -> bool:
    if (
        trip.status is not TripStatus.DRIVER_ARRIVING
        or trip.qr_verified_at is None
        or trip.driver_id is None
        or trip.must_prepay
    ):
        return False
    if settings.HANDOVER_REQUIRED:
        from app.domains.safety import repository as safety_repo

        if await safety_repo.get_handover(db, trip.id, "pickup") is None:
            return False
    profile = await _get_driver_profile(db, trip.driver_id)
    await _begin_ride(db, trip, profile, actor_type, actor_id, event)
    return True


async def _mark_met(
    db: AsyncSession,
    trip: Trip,
    actor_type: TripActorType,
    actor_id: uuid.UUID,
    event: TripEventType,
) -> None:
    now = datetime.now(timezone.utc)
    trip.qr_verified_at = now
    trip.waiting_minutes = 0 if trip.errand_overnight else waiting_minutes_for(trip, now)
    trip.waiting_fee = vnd(settings.WAIT_FEE_PER_MINUTE * trip.waiting_minutes)
    if await start_when_ready(db, trip, actor_type, actor_id, event):
        return
    await trip_events.record(
        db,
        trip.id,
        event,
        from_status=trip.status,
        to_status=trip.status,
        actor_type=actor_type,
        actor_id=actor_id,
    )
    await db.commit()
    await notifications.notify_users(
        [uid for uid in (trip.rider_id, trip.driver_id) if uid],
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=trip.status.value,
    )


async def verify_passenger_pin(
    db: AsyncSession,
    trip: Trip,
    driver: User,
    pin: str,
    *,
    lat: float | None = None,
    lng: float | None = None,
) -> Trip:
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if not trip.passenger_pin:
        raise ConflictError("Chuyến này không đặt hộ, cần khách quét mã QR")
    if trip.status is not TripStatus.DRIVER_ARRIVING:
        raise ConflictError("Chuyến không ở bước chờ đón khách")
    assert_not_queued(trip)
    if trip.driver_arrived_at is None:
        raise ConflictError('Bấm "Đã đến điểm đón" trước, rồi mới nhập mã')
    if trip.qr_verified_at is not None:
        return trip
    if trip.passenger_pin_attempts >= settings.PASSENGER_PIN_MAX_ATTEMPTS:
        raise ConflictError("Nhập sai mã quá nhiều lần. Gọi tổng đài để được hỗ trợ")

    profile = await _get_driver_profile(db, driver.id)
    if lat is not None and lng is not None:
        profile.current_lat, profile.current_lng = lat, lng
    if not secrets.compare_digest(pin.strip().encode(), trip.passenger_pin.encode()):
        trip.passenger_pin_attempts += 1
        if trip.passenger_pin_attempts >= settings.PASSENGER_PIN_MAX_ATTEMPTS:
            await fraud_guards.open_review(
                db,
                driver_id=driver.id,
                kind=FraudType.COLLUSION,
                reason="Nhập sai mã PIN người đi quá số lần cho phép",
                score=0.6,
                trip_id=trip.id,
            )
        await db.commit()
        left = settings.PASSENGER_PIN_MAX_ATTEMPTS - trip.passenger_pin_attempts
        raise ConflictError(f"Mã không đúng. Còn {max(left, 0)} lần thử")

    await _assert_driver_at_pickup(db, trip, profile)
    await _mark_met(db, trip, TripActorType.DRIVER, driver.id, TripEventType.PASSENGER_PIN_VERIFIED)
    log_event(logger, "trip_pin_verified", trip_id=str(trip.id), driver_id=str(driver.id))
    return trip


async def verify_qr(
    db: AsyncSession,
    trip: Trip,
    rider: User,
    qr_token: str,
    *,
    rider_lat: float | None = None,
    rider_lng: float | None = None,
) -> Trip:
    await trips_repo.lock_trip(db, trip)
    if trip.rider_id != rider.id:
        raise PermissionDeniedError("Chỉ khách của chuyến mới được quét QR")
    if trip.driver_id is None:
        raise ConflictError("Chuyến chưa có tài xế")
    if trip.status is not TripStatus.DRIVER_ARRIVING:
        raise ConflictError("Chuyến không ở bước chờ quét mã")

    assert_not_queued(trip)
    if trip.qr_verified_at is not None:
        return trip
    profile = await _get_driver_profile(db, trip.driver_id)
    await fraud_service.check_qr_verified(db, trip, profile, qr_token)

    if trip.driver_arrived_at is None:
        raise ConflictError('Tài xế chưa báo tới điểm đón. Nhờ tài xế bấm "Đã đến điểm đón"')
    pos = await _assert_driver_at_pickup(db, trip, profile)
    if pos is not None and rider_lat is not None and rider_lng is not None:
        apart = haversine_m(pos[0], pos[1], rider_lat, rider_lng)
        if apart > settings.QR_RIDER_DRIVER_RADIUS_M:
            await fraud_guards.open_review(
                db,
                driver_id=trip.driver_id,
                kind=FraudType.COLLUSION,
                reason="Khách quét mã QR khi đang ở xa tài xế",
                score=0.8,
                trip_id=trip.id,
                distance_m=int(apart),
            )
            await db.commit()
            raise ConflictError("Bạn và tài xế đang ở xa nhau. Chỉ quét mã khi đã gặp tài xế")

    profile.active_qr_token = None
    await _mark_met(db, trip, TripActorType.RIDER, rider.id, TripEventType.QR_VERIFIED)
    log_event(logger, "trip_qr_verified", trip_id=str(trip.id), driver_id=str(trip.driver_id))
    return trip


async def meet_code(db: AsyncSession, trip: Trip, driver: User) -> str:
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if trip.status is not TripStatus.DRIVER_ARRIVING:
        raise ConflictError("Chuyến không ở bước chờ quét mã")
    assert_not_queued(trip)
    if trip.qr_verified_at is not None:
        raise ConflictError("Khách đã quét đúng mã rồi")
    profile = await _get_driver_profile(db, driver.id)
    if not profile.active_qr_token:
        profile.active_qr_token = generate_qr_token()
        await db.commit()
    return profile.active_qr_token


async def _clock_shift(redis: Redis, driver_id: uuid.UUID, seen: timedelta) -> timedelta:
    key, slack = f"gps:shift:{driver_id}", settings.GPS_CLOCK_SLACK_SECONDS
    late = seen.total_seconds()
    saved = await redis.get(key)
    known = late if saved is None else float(saved)
    if saved is None or not 0 <= late - known <= slack:
        known = late
        await redis.set(key, late, ex=3600)
    if saved is None and abs(late) <= slack:
        return timedelta(0)
    return timedelta(seconds=known)


async def record_gps_ping(
    db: AsyncSession,
    trip: Trip,
    driver: User,
    lat: float,
    lng: float,
    recorded_at: datetime | None,
    sent_at: datetime | None = None,
) -> None:
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if trip.status not in {TripStatus.DRIVER_ARRIVING, TripStatus.IN_PROGRESS}:
        raise ConflictError("Chỉ ghi GPS khi đang đón khách hoặc đang chạy")
    assert_not_queued(trip)

    await users_service.mark_seen(get_redis(), driver.id)
    now = datetime.now(timezone.utc)
    floor = ensure_utc(trip.matched_at) - timedelta(minutes=1) if trip.matched_at else now
    when = ensure_utc(recorded_at) if recorded_at is not None else now
    if sent_at is not None:
        when += await _clock_shift(get_redis(), driver.id, now - ensure_utc(sent_at))
    if when > now + timedelta(seconds=30) or when < floor:
        when = now

    last = await trips_repo.last_gps_log(db, trip.id, since=trip.matched_at)
    if last is not None:
        meters, speed = fraud_guards.implied_speed_kmh(
            last.lat, last.lng, ensure_utc(last.recorded_at), lat, lng, when
        )
        if fraud_guards.is_teleport(meters, speed):
            item = await fraud_guards.open_review(
                db,
                driver_id=driver.id,
                kind=FraudType.GPS_SPOOFING,
                reason="Vị trí nhảy bất thường trong chuyến",
                score=0.6,
                trip_id=trip.id,
                hold_payout=False,
                jump_m=int(meters),
                speed_kmh=int(speed),
            )
            if (
                item is not None
                and int(item.details.get("occurrences", 1)) >= settings.GPS_SPOOF_FLAGS_FOR_INCIDENT
            ):
                item.details = {**item.details, "hold_payout": True}
            await db.commit()
            log_event(logger, "gps_teleport_dropped", trip_id=str(trip.id), jump_m=str(int(meters)))
            return

    await trips_repo.add_gps_log(db, trip.id, lat, lng, when)
    newest = last is None or when >= ensure_utc(last.recorded_at)
    if newest:
        profile = await _get_driver_profile(db, driver.id)
        profile.current_lat, profile.current_lng = lat, lng
    await db.commit()
    await live.push_fix(get_redis(), driver.id, lat, lng, when)
    card = await live_card.peek(trip.id)
    await notifications.notify_user(
        trip.rider_id,
        ServerEvent.DRIVER_LOCATION,
        trip_id=str(trip.id),
        lat=lat,
        lng=lng,
        **live_card.eta_of(card),
    )
    if newest and card and card.get("goal"):
        await live_card.moved_soon(trip.id, lat, lng)


@dataclass
class RideSoFar:
    points: list
    distance_km: Decimal
    duration_minutes: int
    pickup_km: Decimal | None


async def _ride_so_far(db: AsyncSession, trip: Trip) -> RideSoFar:
    if trip.service == errands.ERRAND and trip.errand_left_at is None:
        raise ConflictError("Cần báo đã tới nơi làm việc và đã xong việc trước khi trả xe")
    all_points = _since(await trips_repo.list_gps_logs(db, trip.id), trip.matched_at)
    ride_points = _since(all_points, trip.qr_verified_at or trip.started_at)

    legs = (
        errands.split_points(trip, ride_points)
        if trip.service == errands.ERRAND
        else (ride_points,)
    )
    distance_km = sum((trips_repo.total_gps_distance_km(leg) for leg in legs), Decimal("0"))
    if distance_km <= 0:
        distance_km = trip.optimal_distance_km or Decimal("0")

    now = datetime.now(timezone.utc)
    started_at = ensure_utc(trip.started_at) or now
    pickup_km = trip.driver_to_pickup_distance_km
    if pickup_km and pickup_km > 0 and (trip.pickup_surcharge or 0) > 0:
        approach = _before(all_points, trip.started_at)
        evidence_km = (
            haversine_km(approach[0].lat, approach[0].lng, trip.pickup_lat, trip.pickup_lng)
            if approach
            else Decimal("0")
        )
        if evidence_km < pickup_km * settings.PICKUP_SURCHARGE_MIN_TRAVEL_RATIO:
            pickup_km = evidence_km
    return RideSoFar(
        points=ride_points,
        distance_km=distance_km,
        duration_minutes=hourly.started_minutes(started_at, now)
        if trip.service == hourly.HOURLY
        else max(int((now - started_at).total_seconds() // 60), 1),
        pickup_km=pickup_km,
    )


def _far_from_dropoff(
    trip: Trip, ride_points: list, lat: float | None, lng: float | None, far_reason: str | None
) -> int | None:
    if trip.dropoff_lat is None or trip.dropoff_lng is None:
        return None
    positions: list[tuple[float, float]] = []
    if lat is not None and lng is not None:
        positions.append((lat, lng))
    if ride_points:
        positions.append((ride_points[-1].lat, ride_points[-1].lng))
    if not positions and settings.TRIP_COMPLETE_REQUIRE_POSITION:
        raise ConflictError("Cần bật định vị để kết thúc chuyến")
    for plat, plng in positions:
        distance_m = int(haversine_m(plat, plng, trip.dropoff_lat, trip.dropoff_lng))
        if distance_m <= settings.TRIP_COMPLETE_RADIUS_M:
            continue
        if not far_reason:
            raise FarFromDropoffError(
                f"Tài xế đang cách điểm đến {distance_m}m, cần ở trong bán kính "
                f"{settings.TRIP_COMPLETE_RADIUS_M}m để kết thúc chuyến",
                details={"distance_m": distance_m},
            )
        return distance_m
    return None


async def _lock_running_trip(db: AsyncSession, trip: Trip, driver: User) -> None:
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if trip.status is not TripStatus.IN_PROGRESS:
        raise ConflictError("Chuyến chưa ở trạng thái đang chạy")


async def payment_due(
    db: AsyncSession,
    trip: Trip,
    driver: User,
    *,
    lat: float | None = None,
    lng: float | None = None,
    far_reason: str | None = None,
) -> Trip:
    await _lock_running_trip(db, trip, driver)
    if trip.settlement is not None:
        return trip
    if trip.prepaid_at is not None:
        raise ConflictError("Khách đã trả trước. Chụp ảnh trả xe rồi kết thúc chuyến")
    ride = await _ride_so_far(db, trip)
    far_reason = (far_reason or "").strip() or None
    _far_from_dropoff(trip, ride.points, lat, lng, far_reason)

    rule = await pricing_service.rule_for_trip(db, trip)
    billed_km = (
        _billed_km(trip)
        if trip.service == errands.ERRAND
        else fraud_service.evaluate_route_deviation(
            actual_distance_km=ride.distance_km,
            optimal_distance_km=trip.optimal_distance_km,
            per_km_rate=rule.per_km,
        ).billable_distance_km
    )
    fare = pricing_service.calculate_fare(
        distance_km=billed_km,
        duration_minutes=ride.duration_minutes,
        time_band=trip.time_band,
        driver_to_pickup_distance_km=ride.pickup_km,
        rule=rule,
        waiting_fee=_extra_fee(trip, ride.duration_minutes),
        driver_share_rate=trip.driver_share_rate,
    )
    from app.domains.promotions import service as promotions_service

    discount = await promotions_service.discount_due(
        db, trip, fare.final_fare, ride.distance_km, ride.duration_minutes
    )
    amount = vnd(fare.final_fare - discount)
    trip.settlement = {
        "amount": str(amount),
        "discount": str(discount),
        "distance_km": str(ride.distance_km),
        "duration_minutes": ride.duration_minutes,
        "pickup_km": None if ride.pickup_km is None else str(ride.pickup_km),
        "far_reason": far_reason,
    }
    await db.commit()
    await _notify_status(trip)
    if amount > 0 and settings.PAYMENT_MODE == "cash_to_driver":
        money = f"{int(amount):,}".replace(",", ".")
        await notifications.push_soon(
            db,
            trip.rider_id,
            title="Hết giờ thuê" if trip.hourly_tariff else "Đã về tới nơi",
            body=f"Bạn trả tài xế {money}đ, tiền mặt hoặc chuyển khoản đều được.",
            data={"type": "trip_status", "trip_id": str(trip.id)},
        )
    return trip


async def resume_trip(db: AsyncSession, trip: Trip, driver: User) -> Trip:
    await _lock_running_trip(db, trip, driver)
    trip.settlement = None
    await db.commit()
    await _notify_status(trip)
    return trip


async def complete_trip(
    db: AsyncSession,
    trip: Trip,
    driver: User,
    *,
    lat: float | None = None,
    lng: float | None = None,
    far_reason: str | None = None,
    idempotency_key: str | None = None,
) -> CompleteResult:
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")

    if trip.status in SETTLED_TRIP_STATUSES:
        return CompleteResult(
            trip=trip,
            fare=await _rebuild_final_fare(db, trip),
            driver_actual_payout=trip.driver_payout or Decimal("0"),
            escrow_deducted=Decimal("0"),
            route_deviation_detected=False,
        )

    assert_not_queued(trip)
    from app.domains.users import repository as users_repo

    profile = await users_repo.lock_driver_profile(db, driver.id)
    if profile is None:
        raise NotFoundError("Không tìm thấy hồ sơ tài xế")

    if trip.status is not TripStatus.IN_PROGRESS or trip.qr_verified_at is None:
        if trip.status in {TripStatus.MATCHED, TripStatus.DRIVER_ARRIVING}:
            await fraud_service.report_ghost_trip(
                db, trip, profile, driver, reason="Kết thúc chuyến khi chưa quét QR"
            )
            await db.commit()
        raise ConflictError("Chuyến chưa ở trạng thái đang chạy")

    if trip.errand_overnight:
        from app.domains.safety import repository as safety_repo

        if await safety_repo.get_handover(db, trip.id, "dropoff") is None:
            raise ConflictError("Chụp ảnh xe ở chỗ đỗ và chỗ để chìa khoá trước khi kết thúc")
    ride = await _ride_so_far(db, trip)
    locked = trip.settlement or {}
    far_reason = (far_reason or "").strip() or locked.get("far_reason")
    far_m = _far_from_dropoff(trip, ride.points, lat, lng, far_reason)
    if far_m is not None:
        await fraud_guards.open_review(
            db,
            driver_id=driver.id,
            kind=FraudType.GPS_SPOOFING,
            reason="Kết thúc chuyến khi còn xa điểm đến",
            score=0.5,
            trip_id=trip.id,
            reason_given=far_reason,
            distance_m=far_m,
        )

    now = datetime.now(timezone.utc)
    is_errand = trip.service == errands.ERRAND
    actual_distance_km = Decimal(locked["distance_km"]) if locked else ride.distance_km
    duration_minutes = locked["duration_minutes"] if locked else ride.duration_minutes
    pickup_km = ride.pickup_km
    if locked:
        pickup_km = None if locked["pickup_km"] is None else Decimal(locked["pickup_km"])
    if pickup_km != trip.driver_to_pickup_distance_km:
        await fraud_guards.open_review(
            db,
            driver_id=driver.id,
            kind=FraudType.GPS_SPOOFING,
            reason="Phụ thu đón xa không khớp quãng đường đi đón thực tế",
            score=0.5,
            trip_id=trip.id,
            claimed_km=str(trip.driver_to_pickup_distance_km),
            gps_km=str(pickup_km),
        )

    rule = await pricing_service.rule_for_trip(db, trip)

    deviation = await fraud_service.check_route_deviation(
        db,
        trip,
        profile,
        actual_distance_km=actual_distance_km,
        per_km_rate=rule.per_km,
    )

    fare = pricing_service.calculate_fare(
        distance_km=_billed_km(trip) if is_errand else deviation.billable_distance_km,
        duration_minutes=duration_minutes,
        time_band=trip.time_band,
        driver_to_pickup_distance_km=pickup_km,
        rule=rule,
        waiting_fee=_extra_fee(trip, duration_minutes),
        driver_share_rate=trip.driver_share_rate,
    )

    insurance_rate = await partners_service.get_insurance_fee_rate(db)
    insurance_fee = (
        vnd(fare.final_fare * insurance_rate) if insurance_rate is not None else fare.insurance_fee
    )

    trip.distance_km = actual_distance_km
    trip.duration_minutes = duration_minutes
    trip.final_fare = fare.final_fare
    trip.pickup_surcharge = fare.pickup_surcharge
    trip.driver_payout = fare.driver_payout
    trip.platform_commission = fare.platform_commission
    trip.insurance_fee = insurance_fee

    from app.domains.partners import driver_points

    await driver_points.lock_wallets(db, trip, driver.id)
    actual_payout = await escrow_service.accrue(db, profile, fare.driver_payout, trip_id=trip.id)
    escrow_deducted = vnd(fare.driver_payout - actual_payout)

    from app.domains.promotions import service as promotions_service

    discount = await promotions_service.apply_on_complete(db, trip)
    rider_pays = fare.final_fare - discount
    if settings.PAYMENT_MODE == "cash_to_driver":
        await payments_service.charge_trip(
            db,
            trip,
            amount=rider_pays,
            method=PaymentMethod.CASH_TO_DRIVER,
            idempotency_key=idempotency_key,
        )
        await payments_service.record_cash_collected(db, driver.id, rider_pays, trip_id=trip.id)
    else:
        await payments_service.charge_trip(
            db, trip, amount=rider_pays, idempotency_key=idempotency_key
        )
    await payments_service.credit_driver_wallet(db, driver.id, actual_payout, trip_id=trip.id)

    commission = await partners_service.record_trip_commission(db, trip)
    await driver_points.pay_owner_bonus(
        db, trip, partner_commission=commission.amount if commission else Decimal("0")
    )

    profile.total_trips += 1
    profile.online_status = (
        OnlineStatus.ON_TRIP
        if await trips_repo.has_other_driving_trip(db, driver.id, trip.id)
        else OnlineStatus.ONLINE
    )

    pair = await fraud_guards.count_pair_trips(
        db, trip.rider_id, driver.id, now - timedelta(hours=24)
    )
    if pair + 1 >= settings.COLLUSION_PAIR_TRIPS_PER_DAY:
        await fraud_guards.open_review(
            db,
            driver_id=driver.id,
            kind=FraudType.COLLUSION,
            reason="Một khách đi liên tục với cùng tài xế trong 24 giờ",
            score=0.7,
            trip_id=trip.id,
            rider_id=str(trip.rider_id),
            pair_trips_24h=pair + 1,
        )
    await _set_status(
        db,
        trip,
        TripStatus.COMPLETED,
        event=TripEventType.COMPLETED,
        actor_type=TripActorType.DRIVER,
        actor_id=driver.id,
        final_fare=str(fare.final_fare),
        driver_payout=str(actual_payout),
        escrow_deducted=str(escrow_deducted),
        distance_km=str(actual_distance_km),
        route_deviation=deviation.is_deviation,
        discount=str(discount),
    )
    await db.commit()

    try:
        from app.domains.incentives import service as incentives_service

        if await incentives_service.evaluate(db, driver.id, trip_id=trip.id):
            await db.commit()
    except Exception:
        await db.rollback()
        await db.refresh(trip)
        await db.refresh(driver)
        logger.exception("incentive_evaluate_failed")

    if trip.restaurant_partner_id is not None:
        partner = await partners_service.get_partner(db, trip.restaurant_partner_id)
        if partner.requires_vat_invoice:
            await get_invoice_service().issue_vat_invoice(trip.id)

    await notifications.notify_user(
        trip.rider_id, ServerEvent.TRIP_COMPLETED, trip_id=str(trip.id), final_fare=str(rider_pays)
    )
    await notifications.notify_user(
        driver.id,
        ServerEvent.TRIP_COMPLETED,
        trip_id=str(trip.id),
        final_fare=str(fare.final_fare),
        driver_payout=str(actual_payout),
    )
    amount = f"{int(rider_pays):,}".replace(",", ".")
    total = f"Tổng tiền {amount}đ." if rider_pays > 0 else "Chuyến này bạn không phải trả gì."
    if trip.errand_overnight:
        await notifications.push_soon(
            db,
            trip.rider_id,
            title="Xe đã về chỗ đỗ",
            body="Mở app để xem ảnh xe và chỗ để chìa khoá.",
            data={"type": "trip_status", "trip_id": str(trip.id), "quiet": "1"},
        )
    else:
        await notifications.push_soon(
            db,
            trip.rider_id,
            title="Cảm ơn bạn đã đi cùng GoAn",
            body=f"{total} Đánh giá tài xế giúp GoAn nha.",
            data={"type": "trip_status", "trip_id": str(trip.id)},
        )
    log_event(
        logger,
        "trip_completed",
        trip_id=str(trip.id),
        final_fare=str(fare.final_fare),
        driver_payout=str(actual_payout),
        escrow_deducted=str(escrow_deducted),
        route_deviation=deviation.is_deviation,
    )
    return CompleteResult(
        trip=trip,
        fare=fare.model_copy(update={"insurance_fee": insurance_fee}),
        driver_actual_payout=actual_payout,
        escrow_deducted=escrow_deducted,
        route_deviation_detected=deviation.is_deviation,
    )


async def _rebuild_final_fare(db: AsyncSession, trip: Trip) -> FareBreakdown:
    rule = await pricing_service.rule_for_trip(db, trip)
    return pricing_service.calculate_fare(
        distance_km=_billed_km(trip),
        duration_minutes=trip.duration_minutes or 0,
        time_band=trip.time_band,
        driver_to_pickup_distance_km=trip.driver_to_pickup_distance_km,
        rule=rule,
        waiting_fee=_extra_fee(trip, trip.duration_minutes or 0),
        driver_share_rate=trip.driver_share_rate,
    )


def driver_not_met(trip: Trip) -> bool:
    return (
        trip.driver_id is not None
        and trip.status in {TripStatus.MATCHED, TripStatus.DRIVER_ARRIVING}
        and trip.driver_arrived_at is None
    )


def can_rematch_after_driver_cancel(trip: Trip, user: User) -> bool:
    return settings.REMATCH_ON_DRIVER_CANCEL and trip.driver_id == user.id and driver_not_met(trip)


async def contact_card(db: AsyncSession, trip: Trip, viewer: User) -> TripContactOut:
    active = trip.status in ACTIVE_TRIP_STATUSES
    if viewer.id == trip.driver_id:
        rider = await db.get(User, trip.rider_id)
        name = trip.passenger_name or (rider.full_name if rider else None)
        phone = trip.passenger_phone or (rider.phone if rider else None)
        return TripContactOut(
            name=name,
            phone=phone if active else None,
            can_call_in_app=active and not trip.passenger_phone,
        )
    if trip.driver_id is None:
        return TripContactOut(name=None, phone=None)
    driver = await db.get(User, trip.driver_id)
    profile = await _get_driver_profile(db, trip.driver_id)
    rated = await trips_repo.count_ratings(db, trip.driver_id)
    from app.domains.onboarding import service as onboarding_service

    ended = ensure_utc(trip.completed_at)
    recent = ended is not None and datetime.now(timezone.utc) - ended < timedelta(
        hours=settings.DRIVER_PHOTO_HOURS_AFTER_TRIP
    )
    photo = (
        await onboarding_service.public_photo_url(db, trip.driver_id) if active or recent else None
    )
    return TripContactOut(
        photo_url=photo,
        name=driver.full_name if driver else None,
        phone=driver.phone if driver and active else None,
        rating_avg=profile.rating_avg if rated else None,
        rating_count=rated,
        total_trips=profile.total_trips,
        years_experience=profile.license_years_experience,
        can_call_in_app=active,
    )


async def cancel_trip(
    db: AsyncSession,
    trip: Trip,
    user: User | StaffUser,
    reason: str | None,
    *,
    on_behalf_of_ops: bool = False,
    redis: Redis | None = None,
) -> Trip:
    await trips_repo.lock_trip(db, trip)
    if on_behalf_of_ops:
        if not reason:
            raise AppError("Huỷ hộ bắt buộc phải ghi lý do")
        target = TripStatus.CANCELLED_BY_RIDER
        actor_type = TripActorType.ADMIN
    elif user.id == trip.rider_id:
        target = TripStatus.CANCELLED_BY_RIDER
        actor_type = TripActorType.RIDER
    elif trip.driver_id is not None and user.id == trip.driver_id:
        if not reason:
            raise AppError("Tài xế huỷ chuyến bắt buộc phải có lý do")
        target = TripStatus.CANCELLED_BY_DRIVER
        actor_type = TripActorType.DRIVER
    else:
        raise PermissionDeniedError("Không có quyền huỷ chuyến này")

    charge_fee = (
        target is TripStatus.CANCELLED_BY_RIDER
        and not on_behalf_of_ops
        and trip.matched_at is not None
        and datetime.now(timezone.utc) - ensure_utc(trip.matched_at)
        > timedelta(minutes=settings.CANCELLATION_GRACE_MINUTES)
    )
    if charge_fee and trip.driver_id is not None:
        charge_fee = await driver_made_real_progress(db, trip)
    if charge_fee and settings.PAYMENT_MODE == "cash_to_driver":
        charge_fee = False

    previous_status = trip.status
    unconfirmed = trip.errand_overnight and trip.prepaid_at is None and trip.amount_due is not None
    met = trip.driver_id is not None and (
        previous_status is TripStatus.IN_PROGRESS or await driver_made_real_progress(db, trip)
    )
    if charge_fee:
        trip.cancellation_fee = vnd(settings.CANCELLATION_FEE)

    await _set_status(
        db,
        trip,
        target,
        event=TripEventType.CANCELLED,
        actor_type=actor_type,
        actor_id=user.id,
        reason=reason or "",
        cancellation_fee=str(trip.cancellation_fee),
        on_behalf_of_ops=on_behalf_of_ops,
    )
    trip.cancellation_reason = reason
    if target is TripStatus.CANCELLED_BY_DRIVER and not on_behalf_of_ops:
        await watch_driver_cancellation(db, trip, previous_status)
    from app.domains.promotions import service as promotions_service

    await promotions_service.release(db, trip)

    if trip.driver_id is not None:
        await free_driver(db, trip)

        if charge_fee and trip.cancellation_fee > 0:
            await payments_service.charge_trip(
                db, trip, amount=trip.cancellation_fee, idempotency_key=f"cancel-{trip.id}"
            )
            await payments_service.credit_driver_wallet(
                db, trip.driver_id, trip.cancellation_fee, trip_id=trip.id
            )

    if trip.prepaid_at is not None or unconfirmed:
        await errands.open_prepay_ticket(db, trip)
    await db.commit()
    if met and redis is not None and trip.driver_id is not None:
        with contextlib.suppress(Exception):
            await private_deals.watch_called_off(redis, trip, trip.driver_id)
    await _notify_status(trip, db)
    if trip.prepaid_at is not None and trip.driver_id is not None:
        await notifications.push_soon(
            db,
            trip.driver_id,
            title="Trả lại tiền cho khách",
            body="Khách đã trả trước cho chuyến vừa huỷ. GoAn đã mở phiếu để theo dõi khoản này.",
            data={"type": "trip_status", "trip_id": str(trip.id)},
        )
    log_event(
        logger,
        "trip_cancelled",
        trip_id=str(trip.id),
        by=target.value,
        reason=reason or "",
        cancellation_fee=str(trip.cancellation_fee),
    )
    return trip


async def driver_made_real_progress(db: AsyncSession, trip: Trip) -> bool:
    if trip.driver_id is None or trip.queued:
        return False
    profile = await _get_driver_profile(db, trip.driver_id)
    pos = await _latest_driver_position(db, trip, profile)
    if pos is None:
        return False
    now_gap_km = haversine_km(pos[0], pos[1], trip.pickup_lat, trip.pickup_lng)
    if now_gap_km * 1000 <= settings.ARRIVE_RADIUS_M:
        return True
    start_km = trip.driver_to_pickup_distance_km
    if start_km is None or start_km <= 0:
        return False
    return now_gap_km <= start_km * Decimal("0.5")


async def watch_driver_cancellation(db: AsyncSession, trip: Trip, previous: TripStatus) -> None:
    if trip.driver_id is None:
        return
    if previous is TripStatus.IN_PROGRESS:
        await fraud_guards.open_review(
            db,
            driver_id=trip.driver_id,
            kind=FraudType.OFF_APP_PAYMENT,
            reason="Tài xế huỷ khi chuyến đang chạy",
            score=0.8,
            trip_id=trip.id,
            reason_given=trip.cancellation_reason or "",
        )
        return
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    count = await trips_repo.count_driver_cancellations(db, trip.driver_id, since)
    if count >= settings.DRIVER_CANCEL_ABUSE_PER_DAY:
        await fraud_guards.open_review(
            db,
            driver_id=trip.driver_id,
            kind=FraudType.CANCEL_ABUSE,
            reason="Tài xế huỷ nhiều chuyến đã nhận trong 24 giờ",
            score=0.4,
            trip_id=trip.id,
            hold_payout=False,
            cancellations_24h=count,
        )


async def mark_driver_arrived(
    db: AsyncSession, trip: Trip, driver: User, lat: float | None, lng: float | None
) -> Trip:
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if trip.status is not TripStatus.DRIVER_ARRIVING:
        raise ConflictError("Chỉ báo đã tới khi đang trên đường đón khách")
    assert_not_queued(trip)
    if trip.driver_arrived_at is not None:
        return trip

    distance_m: float | None = None
    if lat is not None and lng is not None:
        distance_m = haversine_m(lat, lng, trip.pickup_lat, trip.pickup_lng)
        if distance_m > settings.ARRIVE_RADIUS_M:
            raise ConflictError(f"Bạn còn cách điểm đón {int(distance_m)}m")

    trip.driver_arrived_at = datetime.now(timezone.utc)
    await trip_events.record(
        db,
        trip.id,
        TripEventType.DRIVER_ARRIVED,
        from_status=trip.status,
        to_status=trip.status,
        actor_type=TripActorType.DRIVER,
        actor_id=driver.id,
        distance_to_pickup_m=int(distance_m) if distance_m is not None else None,
    )
    await db.commit()
    await notifications.notify_user(
        trip.rider_id,
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=trip.status.value,
        driver_arrived=True,
    )
    await notifications.push_soon(
        db,
        trip.rider_id,
        title="Tài xế đã tới điểm đón",
        body="Mở app để quét mã của tài xế, rồi trả tiền và giao xe."
        if trip.must_prepay
        else f"Miễn phí chờ {settings.WAIT_FREE_MINUTES} phút đầu. Mở app để quét mã của tài xế.",
        data={"type": "trip_status", "trip_id": str(trip.id)},
    )
    log_event(
        logger,
        "trip_driver_arrived",
        trip_id=str(trip.id),
        distance_to_pickup_m=str(int(distance_m)) if distance_m is not None else "",
    )
    return trip


async def rate_trip(
    db: AsyncSession, trip: Trip, rider: User, stars: int, comment: str | None
) -> tuple[TripRating, DriverProfile]:
    await trips_repo.lock_trip(db, trip)
    if trip.rider_id != rider.id:
        raise PermissionDeniedError("Chỉ khách của chuyến mới được đánh giá")
    if trip.status is not TripStatus.COMPLETED:
        raise ConflictError("Chỉ đánh giá được chuyến đã hoàn thành")
    if trip.driver_id is None:
        raise ConflictError("Chuyến không có tài xế để đánh giá")

    existing = await trips_repo.get_rating(db, trip.id)
    if existing is not None:
        raise ConflictError("Chuyến này đã được đánh giá rồi")

    rating = TripRating(
        trip_id=trip.id,
        rider_id=rider.id,
        driver_id=trip.driver_id,
        stars=stars,
        comment=comment,
    )
    db.add(rating)
    await db.flush()

    profile = await _get_driver_profile(db, trip.driver_id)
    avg, total = await trips_repo.driver_rating_stats(db, trip.driver_id)
    profile.rating_avg = avg

    trip.rated_at = datetime.now(timezone.utc)
    await _set_status(
        db,
        trip,
        TripStatus.RATED,
        event=TripEventType.RATED,
        actor_type=TripActorType.RIDER,
        actor_id=rider.id,
        stars=stars,
    )
    await db.commit()
    try:
        from app.domains.incentives import service as incentives_service

        if trip.driver_id and await incentives_service.evaluate(
            db, trip.driver_id, trip_id=trip.id
        ):
            await db.commit()
    except Exception:
        await db.rollback()
        await db.refresh(trip)
        await db.refresh(rating)
        await db.refresh(profile)
        logger.exception("incentive_evaluate_failed")
    log_event(
        logger,
        "trip_rated",
        trip_id=str(trip.id),
        stars=str(stars),
        driver_rating_avg=str(avg),
        driver_total_ratings=str(total),
    )
    return rating, profile


async def _get_driver_profile(db: AsyncSession, driver_user_id: uuid.UUID) -> DriverProfile:
    from app.domains.users import repository as users_repo

    profile = await users_repo.get_driver_profile_by_user(db, driver_user_id)
    if profile is None:
        raise NotFoundError("Không tìm thấy hồ sơ tài xế")
    return profile


def is_future_scheduled(trip: Trip, now: datetime | None = None) -> bool:
    if trip.scheduled_at is None or trip.status is not TripStatus.REQUESTED:
        return False
    now = now or datetime.now(timezone.utc)
    return ensure_utc(trip.scheduled_at) > now + timedelta(
        minutes=settings.SCHEDULE_DISPATCH_LEAD_MINUTES
    )


async def dispatch_due_scheduled(db: AsyncSession, redis) -> int:
    from app.domains.matching import service as matching_service

    now = datetime.now(timezone.utc)
    lead = timedelta(minutes=settings.SCHEDULE_DISPATCH_LEAD_MINUTES)
    rows = await db.scalars(
        select(Trip).where(
            Trip.status == TripStatus.REQUESTED,
            Trip.scheduled_at.is_not(None),
            Trip.scheduled_at <= now + lead,
        )
    )
    started = 0
    for trip in list(rows):
        drivers = await matching_service.find_nearby_drivers(
            db,
            redis,
            lat=trip.pickup_lat,
            lng=trip.pickup_lng,
            dropoff_lat=trip.dropoff_lat,
            dropoff_lng=trip.dropoff_lng,
            for_trip=trip,
        )
        if not drivers and trip.scheduled_at is not None and now < ensure_utc(trip.scheduled_at):
            continue
        await trips_repo.lock_trip(db, trip)
        if trip.status is not TripStatus.REQUESTED:
            await db.commit()
            continue
        trip.requested_at = now
        await db.commit()
        await matching_service.start_matching(db, redis, trip)
        await notifications.notify_user(
            trip.rider_id,
            ServerEvent.TRIP_STATUS_CHANGED,
            trip_id=str(trip.id),
            status=trip.status.value,
        )
        await notifications.send_push(
            db,
            trip.rider_id,
            title="Đang tìm tài xế cho chuyến hẹn",
            body="GoAn đang tìm tài xế đón bạn đúng giờ đã hẹn.",
            data={"type": "trip_status", "trip_id": str(trip.id)},
        )
        started += 1
    return started
