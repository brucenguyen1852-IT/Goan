import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import TimeBand, TripStatus
from app.core.exceptions import AppError
from app.core.geo import haversine_km
from app.core.money import round_to, vnd
from app.core.timeutil import ensure_utc
from app.domains.notifications import service as notifications
from app.domains.pricing import service as pricing_service
from app.domains.trips.models import Trip
from app.websocket.events import ServerEvent

HOURLY = "hourly"
ENDING, OVERTIME = 1, 2


def tariff_for(minutes: int, band: TimeBand) -> dict:
    price = settings.HOURLY_PACKAGES.get(minutes)
    if price is None:
        raise AppError("Gói giờ này không có. Chọn lại một gói")
    factor = pricing_service.band_factor(band)
    return {
        "minutes": minutes,
        "price": str(round_to(price * factor, settings.FARE_ROUND_TO)),
        "overtime_per_minute": str(vnd(settings.HOURLY_OVERTIME_PER_MINUTE * factor)),
        "overtime_max_minutes": settings.HOURLY_OVERTIME_MAX_MINUTES,
    }


def assert_end_near(pickup_lat: float, pickup_lng: float, end_lat: float, end_lng: float) -> None:
    if haversine_km(pickup_lat, pickup_lng, end_lat, end_lng) > settings.HOURLY_END_RADIUS_KM:
        raise AppError(
            f"Nơi kết thúc cần trong {settings.HOURLY_END_RADIUS_KM} km quanh điểm đón. "
            "Đi một chiều xa hơn thì đặt Lái hộ"
        )


def started_minutes(since: datetime, until: datetime) -> int:
    seconds = (ensure_utc(until) - ensure_utc(since)).total_seconds()
    return max(math.ceil(seconds / 60), 1)


def overtime_minutes(trip: Trip, used: int) -> int:
    t = trip.hourly_tariff
    if t is None:
        return 0
    return max(0, min(used - int(t["minutes"]), int(t["overtime_max_minutes"])))


def overtime_fee(trip: Trip, used: int) -> Decimal:
    t = trip.hourly_tariff
    if t is None:
        return Decimal("0")
    return vnd(Decimal(t["overtime_per_minute"]) * overtime_minutes(trip, used))


def clock(trip: Trip) -> dict | None:
    t = trip.hourly_tariff
    if t is None:
        return None
    running = trip.status is TripStatus.IN_PROGRESS and trip.settlement is None
    seconds = 0
    if trip.started_at is not None:
        if running:
            gone = datetime.now(timezone.utc) - ensure_utc(trip.started_at)
            seconds = max(int(gone.total_seconds()), 0)
        elif trip.settlement is not None:
            seconds = int(trip.settlement["duration_minutes"]) * 60
        elif trip.final_fare is not None:
            seconds = (trip.duration_minutes or 0) * 60
    used = math.ceil(seconds / 60)
    return {
        **t,
        "running": running,
        "elapsed_seconds": seconds,
        "overtime_minutes": overtime_minutes(trip, used),
        "overtime_fee": overtime_fee(trip, used),
        "round_to": settings.FARE_ROUND_TO,
    }


def _hours(minutes: int) -> str:
    return f"{minutes // 60} giờ"


async def sweep_notices(db: AsyncSession) -> int:
    now = datetime.now(timezone.utc)
    rows = await db.scalars(
        select(Trip).where(
            Trip.status == TripStatus.IN_PROGRESS,
            Trip.service == HOURLY,
            Trip.hire_notice < OVERTIME,
            Trip.started_at
            <= now
            - timedelta(minutes=min(settings.HOURLY_PACKAGES) - settings.HOURLY_NOTICE_MINUTES),
        )
    )
    sent = 0
    for trip in list(rows):
        t = trip.hourly_tariff
        if t is None or trip.started_at is None or trip.settlement is not None:
            continue
        ends = ensure_utc(trip.started_at) + timedelta(minutes=int(t["minutes"]))
        if now >= ends:
            stage = OVERTIME
        elif now >= ends - timedelta(minutes=settings.HOURLY_NOTICE_MINUTES):
            stage = ENDING
        else:
            continue
        claimed = await db.execute(
            update(Trip)
            .where(
                Trip.id == trip.id,
                Trip.hire_notice < stage,
                Trip.status == TripStatus.IN_PROGRESS,
            )
            .values(hire_notice=stage)
            .returning(Trip.id)
            .execution_options(synchronize_session=False)
        )
        mine = claimed.first() is not None
        await db.commit()
        if not mine:
            continue
        await _tell(db, trip, stage, math.ceil((ends - now).total_seconds() / 60))
        sent += 1
    return sent


async def _tell(db: AsyncSession, trip: Trip, stage: int, left: int) -> None:
    assert trip.hourly_tariff is not None
    fee = f"{int(Decimal(trip.hourly_tariff['overtime_per_minute'])):,}".replace(",", ".")
    hours = _hours(int(trip.hourly_tariff["minutes"]))
    if stage == ENDING:
        heading = f"Còn {left} phút là hết gói {hours}"
        body = f"Đi tiếp thì tính thêm {fee}đ mỗi phút."
    else:
        heading = f"Đã hết gói {hours}"
        body = f"Từ bây giờ tính thêm {fee}đ mỗi phút, tới khi tài xế bấm đã tới nơi."
    people = [u for u in (trip.rider_id, trip.driver_id) if u is not None]
    await notifications.notify_users(
        people,
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=TripStatus.IN_PROGRESS.value,
    )
    for user_id in people:
        await notifications.push_soon(
            db,
            user_id,
            title=heading,
            body=body,
            data={"type": "trip_status", "trip_id": str(trip.id)},
        )
