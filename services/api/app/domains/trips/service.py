"""Trips service (SPEC 5) — vòng đời chuyến đi, chốt tiền, gọi fraud/escrow/payment.

Toàn bộ logic nghiệp vụ nằm ở đây; router chỉ điều phối request/response.
"""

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
from app.domains.partners import service as partners_service
from app.domains.partners.invoice import get_invoice_service
from app.domains.payments import service as payments_service
from app.domains.pricing import service as pricing_service
from app.domains.pricing.schemas import FareBreakdown
from app.domains.trips import errands
from app.domains.trips import events as trip_events
from app.domains.trips import repository as trips_repo
from app.domains.trips.models import Trip, TripRating
from app.domains.trips.schemas import TripContactOut, TripCreate
from app.domains.trips.state_machine import assert_transition
from app.domains.users.models import DriverProfile, User
from app.integrations.maps import RouteResult, get_maps_provider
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
    """Đổi trạng thái và ghi dấu vết trong cùng một transaction.

    Gộp hai việc vào một hàm là có chủ ý: nếu tách ra thì sớm muộn cũng có chỗ đổi trạng
    thái mà quên ghi dấu vết, và dòng thời gian của chuyến sẽ khuyết đúng chỗ cần nhất.
    """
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


# --- Tạo chuyến -----------------------------------------------------------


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
    """GPS ping từ một mốc trở đi (mốc None = lấy hết)."""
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
    """Vị trí tài xế máy chủ đang tin: GPS ping mới nhất của chuyến, rồi tới vị trí hồ sơ."""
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
            # Khoá idempotency do client tự đặt: chỉ trả lại chuyến của CHÍNH người gọi.
            # Không kiểm tra thì đoán/nhặt được khoá của người khác là đọc được chuyến của họ.
            if existing.rider_id != rider.id:
                raise ConflictError("Mã yêu cầu đã được dùng, vui lòng thử lại")
            return existing, await _rebuild_estimate(db, existing)

    # Mỗi khách một chuyến đang mở: chặn đặt hàng loạt để giữ nhiều mã khuyến mãi một lúc,
    # và chặn spam gọi tài xế. Khoá dòng khách để hai lệnh đặt cùng lúc không cùng lọt qua phép đếm.
    await db.execute(select(User.id).where(User.id == rider.id).with_for_update())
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
        # Chuyến hẹn còn xa không tính là "đang mở": vẫn đặt được chuyến đi ngay.
        active = await trips_repo.count_active_trips_for_rider(
            db, rider.id, ACTIVE_TRIP_STATUSES, scheduled_after=now + lead
        )
        if active >= settings.RIDER_MAX_ACTIVE_TRIPS:
            raise ConflictError(
                "Bạn đang có một chuyến chưa xong. Hoàn tất hoặc huỷ chuyến đó trước"
            )

    if payload.errand is not None:
        errands.assert_open_at(scheduled_at or now)
        if payload.promo_code:
            raise AppError("Mã ưu đãi chưa áp dụng cho dịch vụ đưa xe đi việc")

    pickup_lat, pickup_lng = payload.pickup.lat, payload.pickup.lng
    pickup_address = payload.pickup_address
    restaurant_partner_id: uuid.UUID | None = None

    # Đặt xe tại bàn qua QR nhà hàng: pickup lấy theo toạ độ nhà hàng (SPEC 10.1).
    if payload.restaurant_partner_qr_token:
        partner = await partners_service.get_partner_by_qr(db, payload.restaurant_partner_qr_token)
        # Gara chỉ tính cho chuyến đưa xe đi việc, quán chỉ tính cho chuyến về nhà.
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
        # Chỉ người từng đi xong với nhau: không thì ai cũng réo được một tài xế bất kỳ.
        if old is None or old.rider_id != rider.id or old.status not in SETTLED_TRIP_STATUSES:
            raise NotFoundError("Không tìm thấy chuyến cũ để gọi lại tài xế")
        preferred_driver_id = old.driver_id

    requested_at = datetime.now(timezone.utc)
    # Giá theo khung giờ của lúc đi thật, không phải lúc bấm đặt.
    time_band = await pricing_service.resolve_time_band_db(db, scheduled_at or requested_at)
    # Giá 1 nếu đang trong thời gian chạy, không thì Giá 2 — chốt luôn bảng vào chuyến.
    rule = await pricing_service.get_fare_rule(db, time_band, at=scheduled_at or requested_at)

    dropoff_lat, dropoff_lng = payload.dropoff.lat, payload.dropoff.lng
    dropoff_address = payload.dropoff_address
    route: RouteResult | errands.ErrandRoute
    if payload.errand is not None:
        dropoff_lat, dropoff_lng, dropoff_address = pickup_lat, pickup_lng, pickup_address
        time_band = TimeBand.NORMAL  # chỉ chạy ban ngày, giá trọn gói không theo khung giờ
        rule = errands.current_rule()
        route = await errands.plan_route(
            pickup_lat, pickup_lng, payload.errand.stop.lat, payload.errand.stop.lng
        )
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
        distance_km=route.distance_km,
        duration_minutes=route.duration_minutes,
        optimal_distance_km=route.distance_km,
        route_polyline=route.polyline,
        requested_at=requested_at,
        restaurant_partner_id=restaurant_partner_id,
        preferred_driver_id=preferred_driver_id,
        idempotency_key=payload.idempotency_key,
        scheduled_at=scheduled_at,
    )
    if payload.errand is not None:
        trip.service = errands.ERRAND
        trip.errand_type = payload.errand.type
        trip.errand_note = (payload.errand.note or "").strip() or None
        trip.errand_tariff = errands.current_tariff()
        trip.stop_lat, trip.stop_lng = payload.errand.stop.lat, payload.errand.stop.lng
        trip.stop_address = payload.errand.stop_address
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
        # Báo cho người đi: ai đặt, mã PIN, link theo dõi. Lỗi SMS không được làm hỏng chuyến.
        try:
            from app.domains.safety import service as safety_service

            await safety_service.notify_passenger_booked(db, trip, rider)
        except Exception:  # pragma: no cover - phòng thủ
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


def _billed_km(trip: Trip) -> Decimal:
    """Số km tính tiền. Đưa xe đi việc là giá trọn gói theo quãng đường đã báo, không theo GPS."""
    km = trip.optimal_distance_km if trip.service == errands.ERRAND else trip.distance_km
    return km or Decimal("0")


async def get_trip_for_user(db: AsyncSession, trip_id: uuid.UUID, user: User) -> Trip:
    trip = await trips_repo.get_trip(db, trip_id)
    if trip is None:
        raise NotFoundError("Không tìm thấy chuyến")
    if user.role is not UserRole.ADMIN and user.id not in {trip.rider_id, trip.driver_id}:
        raise PermissionDeniedError("Không có quyền với chuyến này")
    return trip


# --- 7.1 Quét QR -> in_progress -----------------------------------------


async def _assert_driver_at_pickup(
    db: AsyncSession, trip: Trip, profile: DriverProfile
) -> tuple[float, float] | None:
    """Tài xế phải đang ở gần điểm đón thì chuyến mới bắt đầu được."""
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
    """Số phút chờ tính tiền: từ lúc tài xế báo đã tới, trừ phần miễn phí, có trần."""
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
    """Chung cho quét QR và nhập PIN: kiểm biên bản nhận xe, chốt phí chờ, chuyển in_progress."""
    if settings.HANDOVER_REQUIRED:
        from app.domains.safety import repository as safety_repo

        if await safety_repo.get_handover(db, trip.id, "pickup") is None:
            raise ConflictError(
                "Tài xế chưa lập biên bản nhận xe. Nhờ tài xế chụp ảnh xe trước khi bắt đầu"
            )
    now = datetime.now(timezone.utc)
    trip.waiting_minutes = waiting_minutes_for(trip, now)
    trip.waiting_fee = vnd(settings.WAIT_FEE_PER_MINUTE * trip.waiting_minutes)
    await _set_status(
        db, trip, TripStatus.QR_VERIFIED, event=event, actor_type=actor_type, actor_id=actor_id
    )
    trip.qr_verified_at = now
    # qr_verified -> in_progress là tự động ngay sau khi xác nhận gặp mặt (SPEC 5.1).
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


async def verify_passenger_pin(
    db: AsyncSession,
    trip: Trip,
    driver: User,
    pin: str,
    *,
    lat: float | None = None,
    lng: float | None = None,
) -> Trip:
    """Chuyến đặt hộ: tài xế nhập mã PIN người đi đọc cho, thay cho bước khách quét QR.

    Mã 4 số đoán được nếu thử mãi, nên khoá sau vài lần sai và đưa vào hàng chờ kiểm soát.
    """
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if not trip.passenger_pin:
        raise ConflictError("Chuyến này không đặt hộ, cần khách quét mã QR")
    if trip.status is not TripStatus.DRIVER_ARRIVING:
        raise ConflictError("Chuyến không ở bước chờ đón khách")
    if trip.passenger_pin_attempts >= settings.PASSENGER_PIN_MAX_ATTEMPTS:
        raise ConflictError("Nhập sai mã quá nhiều lần. Gọi tổng đài để được hỗ trợ")

    profile = await _get_driver_profile(db, driver.id)
    if lat is not None and lng is not None:
        profile.current_lat, profile.current_lng = lat, lng
    if not secrets.compare_digest(pin.strip(), trip.passenger_pin):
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
    await _begin_ride(
        db, trip, profile, TripActorType.DRIVER, driver.id, TripEventType.PASSENGER_PIN_VERIFIED
    )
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
    """Rider quét QR tài xế. Không qua bước này thì chuyến KHÔNG thể vào in_progress.

    QR chứng minh hai người gặp nhau. Mã QR lại là một chuỗi chữ — tài xế gửi ảnh mã cho người
    quen ở xa quét là có "chuyến" mà không ai lái. Vì vậy máy chủ đòi thêm: tài xế đang ở gần
    điểm đón, và nếu app khách gửi vị trí thì khách phải ở cạnh tài xế.
    """
    await trips_repo.lock_trip(db, trip)
    if trip.rider_id != rider.id:
        raise PermissionDeniedError("Chỉ khách của chuyến mới được quét QR")
    if trip.driver_id is None:
        raise ConflictError("Chuyến chưa có tài xế")
    if trip.status is not TripStatus.DRIVER_ARRIVING:
        raise ConflictError("Chuyến không ở bước chờ quét mã")

    profile = await _get_driver_profile(db, trip.driver_id)
    await fraud_service.check_qr_verified(db, trip, profile, qr_token)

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

    await _begin_ride(db, trip, profile, TripActorType.RIDER, rider.id, TripEventType.QR_VERIFIED)
    log_event(logger, "trip_qr_verified", trip_id=str(trip.id), driver_id=str(trip.driver_id))
    return trip


async def meet_code(db: AsyncSession, trip: Trip, driver: User) -> str:
    """Mã đang có hiệu lực của tài xế; phiên trực mất mã thì cấp mã mới."""
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if trip.status is not TripStatus.DRIVER_ARRIVING:
        raise ConflictError("Chuyến không ở bước chờ quét mã")
    profile = await _get_driver_profile(db, driver.id)
    if not profile.active_qr_token:
        profile.active_qr_token = generate_qr_token()
        await db.commit()
    return profile.active_qr_token


async def record_gps_ping(
    db: AsyncSession, trip: Trip, driver: User, lat: float, lng: float, recorded_at: datetime | None
) -> None:
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if trip.status not in {TripStatus.DRIVER_ARRIVING, TripStatus.IN_PROGRESS}:
        raise ConflictError("Chỉ ghi GPS khi đang đón khách hoặc đang chạy")

    # Thời gian do app gửi: chấp nhận cho điểm ghi lúc mất sóng, nhưng không cho ở tương lai
    # hay trước lúc nhận chuyến (dùng để chèn điểm giả vào giữa lộ trình).
    now = datetime.now(timezone.utc)
    floor = ensure_utc(trip.matched_at) - timedelta(minutes=1) if trip.matched_at else now
    when = ensure_utc(recorded_at) if recorded_at is not None else now
    if when > now + timedelta(seconds=30) or when < floor:
        when = now

    last = await trips_repo.last_gps_log(db, trip.id, since=trip.matched_at)
    if last is not None:
        meters, speed = fraud_guards.implied_speed_kmh(
            last.lat, last.lng, ensure_utc(last.recorded_at), lat, lng, when
        )
        if fraud_guards.is_teleport(meters, speed):
            # Không ghi điểm này: một điểm "dịch chuyển tức thời" cộng thẳng vào quãng đường tính tiền.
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
    if last is None or when >= ensure_utc(last.recorded_at):
        # Vị trí hồ sơ phải đi theo: khách xem bản đồ, và bước quét mã dùng nó khi tài xế đứng yên
        # chờ lâu tới mức điểm GPS cuối đã cũ. Để nguyên là máy chủ tưởng tài xế còn ở chỗ nhận chuyến.
        profile = await _get_driver_profile(db, driver.id)
        profile.current_lat, profile.current_lng = lat, lng
    await db.commit()
    await notifications.notify_user(
        trip.rider_id, ServerEvent.DRIVER_LOCATION, trip_id=str(trip.id), lat=lat, lng=lng
    )


# --- Hoàn tất chuyến ------------------------------------------------------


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
    """Chốt chuyến theo đúng thứ tự SPEC 5.2, toàn bộ trong một transaction."""
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")

    # Idempotent: mobile network chập chờn dễ gửi trùng request (SPEC 13).
    # Tính cả `rated`: khách có thể đánh giá rất nhanh, và request complete gửi lại do mất
    # sóng vẫn phải trả về kết quả cũ thay vì báo lỗi.
    if trip.status in SETTLED_TRIP_STATUSES:
        return CompleteResult(
            trip=trip,
            fare=await _rebuild_final_fare(db, trip),
            driver_actual_payout=trip.driver_payout or Decimal("0"),
            escrow_deducted=Decimal("0"),
            route_deviation_detected=False,
        )

    profile = await _get_driver_profile(db, driver.id)

    # Chưa quét QR mà đòi kết thúc chuyến -> đơn ma (SPEC 7.1, 7.5).
    if trip.status is not TripStatus.IN_PROGRESS or trip.qr_verified_at is None:
        if trip.status in {TripStatus.MATCHED, TripStatus.DRIVER_ARRIVING}:
            await fraud_service.report_ghost_trip(
                db, trip, profile, driver, reason="Kết thúc chuyến khi chưa quét QR"
            )
            await db.commit()
        raise ConflictError("Chuyến chưa ở trạng thái đang chạy")

    # Điểm trả xe trùng điểm nhận, nên không có chặng này thì bấm kết thúc được ngay khi vừa nhận xe.
    if trip.service == errands.ERRAND and trip.errand_left_at is None:
        raise ConflictError("Cần báo đã tới nơi làm việc và đã xong việc trước khi trả xe")

    if settings.HANDOVER_REQUIRED:
        from app.domains.safety import repository as safety_repo

        if await safety_repo.get_handover(db, trip.id, "dropoff") is None:
            raise ConflictError("Cần lập biên bản trả xe (chụp ảnh xe) trước khi kết thúc chuyến")

    # Từ lúc tài xế này nhận: chuyến từng có tài xế khác nhận rồi huỷ thì GPS của người trước
    # không được tính cho người sau.
    all_points = _since(await trips_repo.list_gps_logs(db, trip.id), trip.matched_at)
    ride_points = _since(all_points, trip.qr_verified_at)

    # Vị trí lúc bấm kết thúc: app gửi lên, và điểm GPS cuối máy chủ đã ghi. Cả hai (nếu có)
    # phải ở gần điểm đến. Trước đây bỏ trống lat/lng là kết thúc được ở bất cứ đâu.
    if trip.dropoff_lat is not None and trip.dropoff_lng is not None:
        positions: list[tuple[str, float, float]] = []
        if lat is not None and lng is not None:
            positions.append(("app", lat, lng))
        if ride_points:
            positions.append(("gps", ride_points[-1].lat, ride_points[-1].lng))
        if not positions and settings.TRIP_COMPLETE_REQUIRE_POSITION:
            raise ConflictError("Cần bật định vị để kết thúc chuyến")
        for _source, plat, plng in positions:
            distance_to_dropoff = haversine_m(plat, plng, trip.dropoff_lat, trip.dropoff_lng)
            if distance_to_dropoff <= settings.TRIP_COMPLETE_RADIUS_M:
                continue
            reason = (far_reason or "").strip()
            if not reason:
                raise FarFromDropoffError(
                    f"Tài xế đang cách điểm đến {int(distance_to_dropoff)}m, cần ở trong bán kính "
                    f"{settings.TRIP_COMPLETE_RADIUS_M}m để kết thúc chuyến",
                    details={"distance_m": int(distance_to_dropoff)},
                )
            # Khách đổi điểm đến hay ghim sai là chuyện có thật; chặn cứng là chuyến kẹt mãi, tài xế
            # không nhận được cuốc mới. Cho kết thúc, giữ tiền rút, để người xem lại.
            await fraud_guards.open_review(
                db,
                driver_id=driver.id,
                kind=FraudType.GPS_SPOOFING,
                reason="Kết thúc chuyến khi còn xa điểm đến",
                score=0.5,
                trip_id=trip.id,
                reason_given=reason,
                distance_m=int(distance_to_dropoff),
            )
            break

    now = datetime.now(timezone.utc)
    started_at = ensure_utc(trip.started_at) or now
    duration_minutes = max(int((now - started_at).total_seconds() // 60), 1)

    # Chỉ tính quãng đường SAU khi khách quét mã. Điểm GPS lúc đi đón khách trước đây bị cộng
    # luôn vào cước — tài xế càng đón xa, khách càng trả nhiều cho đoạn mình không đi.
    is_errand = trip.service == errands.ERRAND
    legs = errands.split_points(trip, ride_points) if is_errand else (ride_points,)
    actual_distance_km = sum((trips_repo.total_gps_distance_km(leg) for leg in legs), Decimal("0"))
    if actual_distance_km <= 0:
        actual_distance_km = trip.optimal_distance_km or Decimal("0")

    # Phụ thu đón xa tính theo vị trí tài xế báo lúc nhận chuyến — con số đó app tự khai.
    # Chỉ trả khi GPS lúc đi đón cho thấy tài xế thật sự chạy một quãng tương xứng.
    pickup_km = trip.driver_to_pickup_distance_km
    if pickup_km and pickup_km > 0 and (trip.pickup_surcharge or 0) > 0:
        approach = _before(all_points, trip.qr_verified_at)
        evidence_km = (
            haversine_km(approach[0].lat, approach[0].lng, trip.pickup_lat, trip.pickup_lng)
            if approach
            else Decimal("0")
        )
        if evidence_km < pickup_km * settings.PICKUP_SURCHARGE_MIN_TRAVEL_RATIO:
            await fraud_guards.open_review(
                db,
                driver_id=driver.id,
                kind=FraudType.GPS_SPOOFING,
                reason="Phụ thu đón xa không khớp quãng đường đi đón thực tế",
                score=0.5,
                trip_id=trip.id,
                claimed_km=str(pickup_km),
                gps_km=str(evidence_km),
            )
            pickup_km = evidence_km

    rule = await pricing_service.rule_for_trip(db, trip)

    # (2) Chống gian lận chạy vòng TRƯỚC khi chốt tiền.
    deviation = await fraud_service.check_route_deviation(
        db,
        trip,
        profile,
        actual_distance_km=actual_distance_km,
        per_km_rate=rule.per_km,
    )

    # (1) Tính cước theo số liệu thực tế (đã cap nếu chạy vòng).
    fare = pricing_service.calculate_fare(
        distance_km=_billed_km(trip) if is_errand else deviation.billable_distance_km,
        duration_minutes=duration_minutes,
        time_band=trip.time_band,
        driver_to_pickup_distance_km=pickup_km,
        rule=rule,
        waiting_fee=trip.waiting_fee + trip.errand_wait_fee,
        driver_share_rate=trip.driver_share_rate,
    )

    insurance_rate = await partners_service.get_insurance_fee_rate(db)
    insurance_fee = (
        vnd(fare.final_fare * insurance_rate) if insurance_rate is not None else fare.insurance_fee
    )

    # (3) Ghi nhận doanh thu vào trip.
    trip.distance_km = actual_distance_km
    trip.duration_minutes = duration_minutes
    trip.final_fare = fare.final_fare
    trip.pickup_surcharge = fare.pickup_surcharge
    trip.driver_payout = fare.driver_payout
    trip.platform_commission = fare.platform_commission
    trip.insurance_fee = insurance_fee

    # (4) Trích ký quỹ 15% từ driver_payout nếu đang tích luỹ.
    actual_payout = await escrow_service.accrue(db, profile, fare.driver_payout, trip_id=trip.id)
    escrow_deducted = vnd(fare.driver_payout - actual_payout)

    # (5) Thu tiền rider + cộng ví tài xế (pending). Khuyến mãi chỉ giảm phần khách trả —
    # nền tảng chịu, phần của tài xế vẫn tính trên cước gộp ở bước (1).
    from app.domains.promotions import service as promotions_service

    discount = await promotions_service.apply_on_complete(db, trip)
    rider_pays = fare.final_fare - discount
    if settings.PAYMENT_MODE == "cash_to_driver":
        # Khách trả thẳng tài xế: ghi nhận đã thu, rồi trừ đúng số tiền tài xế cầm vào ví
        # của tài xế. Phần của tài xế vẫn cộng như thường bên dưới.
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
    from app.domains.partners import driver_points

    await driver_points.pay_owner_bonus(
        db, trip, partner_commission=commission.amount if commission else Decimal("0")
    )

    profile.total_trips += 1
    profile.online_status = OnlineStatus.ONLINE

    # Cùng một khách đi với cùng một tài xế quá nhiều chuyến trong ngày: dấu hiệu tạo chuyến
    # giả để ăn thưởng/khuyến mãi. Vào hàng chờ duyệt, giữ tiền rút trong lúc chờ.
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

    # Thưởng chương trình: tính sau khi chuyến đã chốt, lỗi ở đây không được làm hỏng chuyến.
    try:
        from app.domains.incentives import service as incentives_service

        if await incentives_service.evaluate(db, driver.id, trip_id=trip.id):
            await db.commit()
    except Exception:  # pragma: no cover - phòng thủ
        await db.rollback()
        logger.exception("incentive_evaluate_failed")

    # Hoá đơn VAT cho chuyến từ khách sạn đối tác (SPEC 10.2).
    if trip.restaurant_partner_id is not None:
        partner = await partners_service.get_partner(db, trip.restaurant_partner_id)
        if partner.requires_vat_invoice:
            await get_invoice_service().issue_vat_invoice(trip.id)

    # (6) Emit WS event cho cả rider và driver.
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
    await notifications.push_soon(
        db,
        trip.rider_id,
        title="Xe đã về tới nơi",
        body=f"Tổng tiền {amount}đ. Kiểm tra xe và đánh giá tài xế trong app.",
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
        waiting_fee=trip.waiting_fee + trip.errand_wait_fee,
        driver_share_rate=trip.driver_share_rate,
    )


# --- Huỷ chuyến -----------------------------------------------------------


def can_rematch_after_driver_cancel(trip: Trip, user: User) -> bool:
    """Tài xế của chuyến huỷ khi CHƯA báo tới nơi -> tìm người khác thay vì huỷ chuyến của khách."""
    return (
        settings.REMATCH_ON_DRIVER_CANCEL
        and trip.driver_id == user.id
        and trip.status in {TripStatus.MATCHED, TripStatus.DRIVER_ARRIVING}
        and trip.driver_arrived_at is None
    )


async def contact_card(db: AsyncSession, trip: Trip, viewer: User) -> TripContactOut:
    """Tên và số gọi của người bên kia. Hết chuyến thì ẩn số: không ai muốn khách cũ gọi lúc 2h sáng."""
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

    # Sau chuyến còn xem được trong thời hạn khiếu nại, rồi thôi: ảnh mặt không phải để lưu làm kỷ niệm.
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
        # Chưa ai đánh giá thì đừng khoe 5,0 sao — đó là giá trị khởi tạo, không phải lời khen.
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
    """Huỷ chuyến. Khách huỷ muộn thì chịu phí huỷ, và phí đó ĐƯỢC TRẢ CHO TÀI XẾ.

    `on_behalf_of_ops`: CSKH huỷ hộ khi khách gọi tổng đài hoặc tài xế mất liên lạc. Bắt
    buộc có lý do và ghi rõ người thao tác vào dòng thời gian của chuyến.
    """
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

    # Khách huỷ muộn (quá X phút sau khi ghép) thì chịu phí huỷ. CSKH huỷ hộ thì miễn phí —
    # nếu tính phí thì mọi cuộc gọi tổng đài đều thành một khoản tranh chấp.
    charge_fee = (
        target is TripStatus.CANCELLED_BY_RIDER
        and not on_behalf_of_ops
        and trip.matched_at is not None
        and datetime.now(timezone.utc) - ensure_utc(trip.matched_at)
        > timedelta(minutes=settings.CANCELLATION_GRACE_MINUTES)
    )
    # Phí huỷ là tiền của khách trả cho công tài xế chạy tới. Tài xế nhận chuyến rồi đứng yên
    # chờ khách sốt ruột huỷ thì không có công nào cả. Chỉ thu khi tài xế đã ở gần điểm đón,
    # hoặc đã đi được ít nhất một nửa quãng tới điểm đón theo GPS.
    if charge_fee and trip.driver_id is not None:
        charge_fee = await driver_made_real_progress(db, trip)
    # Khách trả tiền mặt cho tài xế: khi huỷ thì không có kênh nào để thu phí huỷ.
    if charge_fee and settings.PAYMENT_MODE == "cash_to_driver":
        charge_fee = False

    previous_status = trip.status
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
        profile = await _get_driver_profile(db, trip.driver_id)
        if profile.online_status is OnlineStatus.ON_TRIP:
            profile.online_status = OnlineStatus.ONLINE

        # Phí huỷ phải THỰC SỰ tới tay tài xế. Trước đây con số chỉ được ghi vào bảng trips
        # và không có bút toán nào — tài xế chạy tới điểm đón rồi bị huỷ là mất công trắng.
        if charge_fee and trip.cancellation_fee > 0:
            await payments_service.charge_trip(
                db, trip, amount=trip.cancellation_fee, idempotency_key=f"cancel-{trip.id}"
            )
            await payments_service.credit_driver_wallet(
                db, trip.driver_id, trip.cancellation_fee, trip_id=trip.id
            )

    await db.commit()
    if met and redis is not None and trip.driver_id is not None:
        with contextlib.suppress(Exception):  # Redis hỏng không được làm hỏng việc huỷ chuyến
            await private_deals.watch_called_off(redis, trip, trip.driver_id)
    await _notify_status(trip, db)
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
    if trip.driver_id is None:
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
    """Tài xế huỷ: huỷ GIỮA chuyến là dấu hiệu nhận tiền mặt ngoài app; huỷ hàng loạt là lựa cuốc."""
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
    # Trạng thái huỷ của chuyến này đã được đặt nên đã nằm trong số đếm.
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


# --- Tài xế báo đã tới điểm đón ------------------------------------------


async def mark_driver_arrived(
    db: AsyncSession, trip: Trip, driver: User, lat: float | None, lng: float | None
) -> Trip:
    """Mốc "tài xế đã tới điểm đón".

    Trước đây không có mốc này: `driver_arriving` được đặt ngay lúc tài xế bấm nhận chuyến,
    nên app khách hiện "tài xế đã đến" khi tài xế còn cách vài km. Đây là trạng thái phụ
    (một mốc thời gian), không phải trạng thái mới trong state machine — chuyến vẫn ở
    `driver_arriving` cho tới khi khách quét QR.
    """
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if trip.status is not TripStatus.DRIVER_ARRIVING:
        raise ConflictError("Chỉ báo đã tới khi đang trên đường đón khách")
    if trip.driver_arrived_at is not None:
        return trip  # idempotent: bấm hai lần không đổi gì

    distance_m: float | None = None
    if lat is not None and lng is not None:
        distance_m = haversine_m(lat, lng, trip.pickup_lat, trip.pickup_lng)
        # Báo "đã tới" khi còn ở xa: khách tưởng tài xế đang đợi, sốt ruột huỷ và chịu phí.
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
        body=f"Miễn phí chờ {settings.WAIT_FREE_MINUTES} phút đầu. Mở app để quét mã bắt đầu chuyến.",
        data={"type": "trip_status", "trip_id": str(trip.id)},
    )
    log_event(
        logger,
        "trip_driver_arrived",
        trip_id=str(trip.id),
        distance_to_pickup_m=str(int(distance_m)) if distance_m is not None else "",
    )
    return trip


# --- Đánh giá sau chuyến --------------------------------------------------


async def rate_trip(
    db: AsyncSession, trip: Trip, rider: User, stars: int, comment: str | None
) -> tuple[TripRating, DriverProfile]:
    """Khách đánh giá tài xế — bước cuối của vòng đời chuyến (deck mục 3.3: `rated`)."""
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
    # Tính lại trung bình từ toàn bộ đánh giá thay vì cộng dồn tăng dần: cộng dồn thì mọi
    # lần sửa/xoá đánh giá về sau đều làm lệch vĩnh viễn, và không đối chiếu lại được.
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
    except Exception:  # pragma: no cover - phòng thủ
        await db.rollback()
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


def distance_driver_to_pickup(driver_lat: float, driver_lng: float, trip: Trip) -> Decimal:
    return haversine_km(driver_lat, driver_lng, trip.pickup_lat, trip.pickup_lng)


# --- Chuyến hẹn giờ -------------------------------------------------------


def is_future_scheduled(trip: Trip, now: datetime | None = None) -> bool:
    """Chuyến hẹn chưa tới lúc tìm tài xế."""
    if trip.scheduled_at is None or trip.status is not TripStatus.REQUESTED:
        return False
    now = now or datetime.now(timezone.utc)
    return ensure_utc(trip.scheduled_at) > now + timedelta(
        minutes=settings.SCHEDULE_DISPATCH_LEAD_MINUTES
    )


async def dispatch_due_scheduled(db: AsyncSession, redis) -> int:
    """Celery beat mỗi phút: chuyến hẹn tới giờ thì bắt đầu tìm tài xế.

    Chưa có tài xế quanh đó mà vẫn còn trước giờ hẹn thì chờ phút sau tìm lại, không báo
    "không tìm được" sớm cho khách.
    """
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
        )
        if not drivers and trip.scheduled_at is not None and now < ensure_utc(trip.scheduled_at):
            continue
        trip.requested_at = now
        await db.commit()
        await matching_service.start_matching(db, redis, trip)
        await notifications.send_push(
            db,
            trip.rider_id,
            title="Đang tìm tài xế cho chuyến hẹn",
            body="GoAn đang tìm tài xế đón bạn đúng giờ đã hẹn.",
            data={"type": "trip_status", "trip_id": str(trip.id)},
        )
        started += 1
    return started
