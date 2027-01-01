import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import TripActorType, TripEventType, TripStatus
from app.core.exceptions import AppError, ConflictError, PermissionDeniedError
from app.core.geo import haversine_m
from app.core.money import vnd
from app.core.timeutil import ensure_utc
from app.domains.notifications import service as notifications
from app.domains.pricing import service as pricing_service
from app.domains.pricing.constants import FareRule
from app.domains.trips import events as trip_events
from app.domains.trips import repository as trips_repo
from app.domains.trips.models import Trip, TripGpsLog
from app.domains.users.models import User
from app.integrations.maps import get_maps_provider
from app.websocket.events import ServerEvent

ERRAND = "errand"
ERRAND_NAMES = {
    "inspection": "đăng kiểm",
    "maintenance": "bảo dưỡng",
    "wash": "rửa xe",
    "charging": "sạc điện",
}


@dataclass
class ErrandRoute:
    distance_km: Decimal
    duration_minutes: int
    polyline: str | None


def current_tariff(overnight: bool = False) -> dict:
    if overnight:
        return {
            "a_km": str(settings.OVERNIGHT_INCLUDED_KM),
            "a_price": str(settings.OVERNIGHT_BASE_PRICE),
            "b_price_per_km": str(settings.OVERNIGHT_PRICE_PER_KM),
            "free_minutes": settings.OVERNIGHT_WAIT_MINUTES,
            "fee_per_minute": "0",
            "max_minutes": 0,
            "flat": True,
        }
    return {
        "a_km": str(settings.ERRAND_INCLUDED_KM),
        "a_price": str(settings.ERRAND_BASE_PRICE),
        "b_price_per_km": str(settings.ERRAND_PRICE_PER_KM),
        "free_minutes": settings.ERRAND_FREE_WAIT_MINUTES,
        "fee_per_minute": str(settings.ERRAND_WAIT_FEE_PER_MINUTE),
        "max_minutes": settings.ERRAND_WAIT_MAX_BILLABLE_MINUTES,
    }


def current_rule(overnight: bool = False) -> FareRule:
    return pricing_service.errand_rule(current_tariff(overnight))


def is_open(hour: int, overnight: bool) -> bool:
    if overnight:
        return hour >= settings.OVERNIGHT_START_HOUR or hour < settings.OVERNIGHT_END_HOUR
    return settings.ERRAND_START_HOUR <= hour < settings.ERRAND_END_HOUR


def assert_open_at(at: datetime, overnight: bool = False) -> None:
    if is_open(pricing_service.local_hour(at), overnight):
        return
    if overnight:
        raise AppError(
            f"Sạc qua đêm nhận xe từ {settings.OVERNIGHT_START_HOUR} giờ tối đến "
            f"{settings.OVERNIGHT_END_HOUR} giờ sáng. Chọn Hẹn giờ để đặt trước"
        )
    else:
        raise AppError(
            f"Dịch vụ đưa xe đi việc nhận từ {settings.ERRAND_START_HOUR} giờ đến "
            f"{settings.ERRAND_END_HOUR} giờ. Chọn Hẹn giờ để đặt trước"
        )


async def plan_route(
    pickup_lat: float, pickup_lng: float, stop_lat: float, stop_lng: float
) -> ErrandRoute:
    if haversine_m(pickup_lat, pickup_lng, stop_lat, stop_lng) < settings.ERRAND_MIN_STOP_M:
        raise AppError("Nơi làm việc trùng với chỗ nhận xe. Chọn lại địa điểm")
    maps = get_maps_provider()
    out = await maps.get_route(pickup_lat, pickup_lng, stop_lat, stop_lng)
    back = await maps.get_route(stop_lat, stop_lng, pickup_lat, pickup_lng)
    lines = [p for p in (out.polyline, back.polyline) if p]
    return ErrandRoute(
        distance_km=out.distance_km + back.distance_km,
        duration_minutes=out.duration_minutes + back.duration_minutes,
        polyline=";".join(lines) or None,
    )


def split_points(trip: Trip, points: list[TripGpsLog]) -> tuple[list[TripGpsLog], list[TripGpsLog]]:
    if trip.errand_arrived_at is None or trip.errand_left_at is None:
        return points, []
    arrived, left = ensure_utc(trip.errand_arrived_at), ensure_utc(trip.errand_left_at)
    return (
        [p for p in points if ensure_utc(p.recorded_at) <= arrived],
        [p for p in points if ensure_utc(p.recorded_at) >= left],
    )


def _check(trip: Trip, driver: User) -> None:
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if trip.service != ERRAND:
        raise ConflictError("Chuyến này không phải dịch vụ đưa xe đi việc")
    if trip.status is not TripStatus.IN_PROGRESS:
        raise ConflictError("Chỉ báo được khi đang giữ xe của khách")


async def _positions(
    db: AsyncSession, trip: Trip, lat: float | None, lng: float | None
) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    if lat is not None and lng is not None:
        out.append((lat, lng))
    last = await trips_repo.last_gps_log(db, trip.id, since=trip.matched_at)
    if last is not None:
        age = datetime.now(timezone.utc) - ensure_utc(last.recorded_at)
        if age <= timedelta(seconds=settings.DRIVER_POSITION_MAX_AGE_SECONDS):
            out.append((last.lat, last.lng))
    return out


def _gap_m(trip: Trip, lat: float, lng: float) -> float:
    if trip.stop_lat is None or trip.stop_lng is None:
        raise ConflictError("Chuyến thiếu địa điểm làm việc")
    return haversine_m(lat, lng, trip.stop_lat, trip.stop_lng)


async def _announce(
    db: AsyncSession, trip: Trip, driver_id: uuid.UUID, event: TripEventType, title: str, body: str
) -> None:
    await trip_events.record(
        db,
        trip.id,
        event,
        from_status=trip.status,
        to_status=trip.status,
        actor_type=TripActorType.DRIVER,
        actor_id=driver_id,
        wait_minutes=trip.errand_wait_minutes,
        wait_fee=str(trip.errand_wait_fee),
    )
    await db.commit()
    await notifications.notify_user(
        trip.rider_id,
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=trip.status.value,
    )
    if trip.errand_overnight:
        return
    await notifications.push_soon(
        db,
        trip.rider_id,
        title=title,
        body=body,
        data={"type": "trip_status", "trip_id": str(trip.id)},
    )


async def mark_arrived(
    db: AsyncSession, trip: Trip, driver: User, lat: float | None, lng: float | None
) -> Trip:
    await trips_repo.lock_trip(db, trip)
    _check(trip, driver)
    if trip.errand_arrived_at is not None:
        return trip
    positions = await _positions(db, trip, lat, lng)
    if not positions and settings.TRIP_COMPLETE_REQUIRE_POSITION:
        raise ConflictError("Cần bật định vị để báo đã tới nơi")
    for plat, plng in positions:
        gap = _gap_m(trip, plat, plng)
        if gap > settings.ARRIVE_RADIUS_M:
            raise ConflictError(f"Bạn còn cách nơi làm việc {int(gap)}m")
    trip.errand_arrived_at = datetime.now(timezone.utc)
    await _announce(
        db,
        trip,
        driver.id,
        TripEventType.ERRAND_ARRIVED,
        "Xe đã tới nơi làm việc",
        f"Gồm sẵn {(trip.errand_tariff or current_tariff())['free_minutes']} phút chờ. "
        "Phí của gara hoặc trạm bạn chuyển thẳng cho họ.",
    )
    return trip


def wait_minutes(trip: Trip, until: datetime) -> int:
    if trip.errand_arrived_at is None:
        return 0
    tariff = trip.errand_tariff or current_tariff()
    waited = int((ensure_utc(until) - ensure_utc(trip.errand_arrived_at)).total_seconds() // 60)
    return max(0, min(waited - int(tariff["free_minutes"]), int(tariff["max_minutes"])))


async def mark_done(
    db: AsyncSession, trip: Trip, driver: User, lat: float | None, lng: float | None
) -> Trip:
    await trips_repo.lock_trip(db, trip)
    _check(trip, driver)
    if trip.errand_arrived_at is None:
        raise ConflictError("Cần báo đã tới nơi làm việc trước")
    if trip.errand_left_at is not None:
        return trip
    arrived = ensure_utc(trip.errand_arrived_at)
    left = datetime.now(timezone.utc)
    positions = await _positions(db, trip, lat, lng)
    if any(_gap_m(trip, a, b) > settings.ARRIVE_RADIUS_M for a, b in positions):
        left = max(
            (
                ensure_utc(p.recorded_at)
                for p in await trips_repo.list_gps_logs(db, trip.id)
                if ensure_utc(p.recorded_at) >= arrived
                and _gap_m(trip, p.lat, p.lng) <= settings.ARRIVE_RADIUS_M
            ),
            default=arrived,
        )
    trip.errand_left_at = left
    trip.errand_wait_minutes = wait_minutes(trip, left)
    tariff = trip.errand_tariff or current_tariff()
    trip.errand_wait_fee = vnd(Decimal(tariff["fee_per_minute"]) * trip.errand_wait_minutes)
    await _announce(
        db,
        trip,
        driver.id,
        TripEventType.ERRAND_DONE,
        "Xong việc, xe đang về",
        "Tài xế đang đưa xe về chỗ bạn. Mở app để theo dõi.",
    )
    return trip


async def mark_prepaid(db: AsyncSession, trip: Trip, driver: User) -> Trip:
    from app.domains.trips import service as trips_service

    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver.id:
        raise PermissionDeniedError("Chuyến không thuộc về tài xế này")
    if trip.prepaid_at is not None:
        return trip
    if not trip.errand_overnight:
        raise ConflictError("Chuyến này trả tiền khi tới nơi, không thu trước")
    if trip.amount_due is None:
        raise ConflictError("Gặp khách và xác nhận đúng mã rồi mới thu tiền")
    amount = trip.amount_due
    trip.prepaid_at = datetime.now(timezone.utc)
    await trip_events.record(
        db,
        trip.id,
        TripEventType.PREPAID,
        from_status=trip.status,
        to_status=trip.status,
        actor_type=TripActorType.DRIVER,
        actor_id=driver.id,
        amount=str(amount),
    )
    if await trips_service.start_when_ready(
        db, trip, TripActorType.DRIVER, driver.id, TripEventType.PREPAID
    ):
        return trip
    await db.commit()
    await notifications.notify_users(
        [trip.rider_id, driver.id],
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=trip.status.value,
    )
    return trip


async def open_prepay_ticket(db: AsyncSession, trip: Trip) -> None:
    from app.domains.support import service as support_service
    from app.domains.support.constants import TicketCategory, TicketPriority

    rider = await db.get(User, trip.rider_id)
    if rider is None:
        raise ConflictError("Không tìm thấy khách của chuyến")
    money = f"{int(trip.estimated_fare or 0):,}đ".replace(",", ".")
    if trip.prepaid_at is not None:
        subject = f"Chuyến đã trả trước {money} bị huỷ"
        body = (
            f"Chuyến sạc qua đêm bị huỷ sau khi tài xế xác nhận đã nhận {money}. "
            "GoAn mở phiếu này để theo dõi việc trả lại tiền. Nhận lại đủ tiền rồi thì nhắn vào đây"
        )
    else:
        subject = f"Chuyến huỷ lúc đang chờ trả {money}"
        body = (
            f"Chuyến sạc qua đêm bị huỷ khi app đang hiện số tiền {money}, tài xế chưa xác nhận đã "
            "nhận. GoAn mở phiếu này để hỏi lại hai bên. Nếu đã trả tiền thì nhắn vào đây"
        )
    await support_service.create_ticket(
        db,
        user=rider,
        subject=subject,
        category=TicketCategory.PAYMENT,
        priority=TicketPriority.HIGH,
        trip_id=trip.id,
        body=body,
        follow_up=True,
    )
