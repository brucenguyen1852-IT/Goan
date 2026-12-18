import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES
from app.core.logging import log_event
from app.domains.incentives.models import IncentiveAward
from app.domains.incentives.programs import PROGRAMS, Program
from app.domains.trips.models import Trip, TripRating

logger = logging.getLogger("goan.incentives")
VN = timedelta(hours=7)


@dataclass
class Period:
    key: str
    start: datetime  # UTC
    end: datetime  # UTC


def day_period(now: datetime) -> Period:
    local = (now + VN).date()
    start = datetime(local.year, local.month, local.day, tzinfo=timezone.utc) - VN
    return Period(key=local.isoformat(), start=start, end=start + timedelta(days=1))


def week_period(now: datetime) -> Period:
    local = (now + VN).date()
    monday = local - timedelta(days=local.weekday())
    start = datetime(monday.year, monday.month, monday.day, tzinfo=timezone.utc) - VN
    iso = monday.isocalendar()
    return Period(key=f"{iso.year}-W{iso.week:02d}", start=start, end=start + timedelta(days=7))


def period_for(program: Program, now: datetime) -> Period:
    return day_period(now) if program.kind == "daily_trips" else week_period(now)


async def count_trips(db: AsyncSession, driver_id: uuid.UUID, period: Period) -> int:
    """Số chuyến ĐỦ ĐIỀU KIỆN tính thưởng trong kỳ.

    Thưởng theo số chuyến là mồi ngon nhất cho gian lận: tài xế rủ người quen (hoặc tự dùng
    sim thứ hai) đặt liền 5 chuyến 300m là ăn 50.000đ. Vì vậy chỉ đếm chuyến:
    - đủ dài và đủ lâu (INCENTIVE_MIN_TRIP_KM / INCENTIVE_MIN_TRIP_MINUTES);
    - mỗi khách góp tối đa INCENTIVE_MAX_TRIPS_PER_RIDER chuyến trong kỳ — muốn đủ 5 chuyến
      phải chở ít nhất 3 khách khác nhau.
    """
    stmt = (
        select(Trip.rider_id, func.count(Trip.id))
        .where(
            Trip.driver_id == driver_id,
            Trip.status.in_(SETTLED_TRIP_STATUSES),
            Trip.completed_at >= period.start,
            Trip.completed_at < period.end,
            Trip.distance_km >= settings.INCENTIVE_MIN_TRIP_KM,
            Trip.duration_minutes >= settings.INCENTIVE_MIN_TRIP_MINUTES,
        )
        .group_by(Trip.rider_id)
    )
    cap = settings.INCENTIVE_MAX_TRIPS_PER_RIDER
    return sum(min(int(n), cap) for _rider, n in (await db.execute(stmt)).all())


async def average_rating(db: AsyncSession, driver_id: uuid.UUID, period: Period) -> float | None:
    stmt = (
        select(func.avg(TripRating.stars))
        .join(Trip, Trip.id == TripRating.trip_id)
        .where(
            TripRating.driver_id == driver_id,
            Trip.completed_at >= period.start,
            Trip.completed_at < period.end,
        )
    )
    value = (await db.execute(stmt)).scalar_one()
    return float(value) if value is not None else None


@dataclass
class ProgramProgress:
    program: Program
    period: Period
    trips: int
    rating: float | None
    achieved: bool
    awarded: bool


def _met(program: Program, trips: int, rating: float | None) -> bool:
    if trips < program.target_trips:
        return False
    if program.min_rating is not None:
        return rating is not None and rating >= program.min_rating
    return True


async def progress(
    db: AsyncSession, driver_id: uuid.UUID, *, now: datetime | None = None
) -> list[ProgramProgress]:
    now = now or datetime.now(timezone.utc)
    out: list[ProgramProgress] = []
    for program in PROGRAMS:
        period = period_for(program, now)
        trips = await count_trips(db, driver_id, period)
        rating = (
            await average_rating(db, driver_id, period) if program.min_rating is not None else None
        )
        awarded = (
            await db.execute(
                select(IncentiveAward.id).where(
                    IncentiveAward.driver_id == driver_id,
                    IncentiveAward.program_code == program.code,
                    IncentiveAward.period_key == period.key,
                )
            )
        ).first() is not None
        out.append(
            ProgramProgress(program, period, trips, rating, _met(program, trips, rating), awarded)
        )
    return out


async def evaluate(
    db: AsyncSession,
    driver_id: uuid.UUID,
    *,
    trip_id: uuid.UUID | None = None,
    now: datetime | None = None,
) -> list[IncentiveAward]:
    """Gọi sau khi chuyến chốt tiền (và sau khi khách đánh giá). Đạt mốc chưa thưởng thì chi ngay."""
    from app.domains.payments.service import credit_driver_incentive

    awarded: list[IncentiveAward] = []
    for p in await progress(db, driver_id, now=now):
        if not p.achieved or p.awarded:
            continue
        try:
            async with db.begin_nested():
                tx = await credit_driver_incentive(db, driver_id, p.program.reward, trip_id=trip_id)
                award = IncentiveAward(
                    driver_id=driver_id,
                    program_code=p.program.code,
                    period_key=p.period.key,
                    amount=p.program.reward,
                    trip_id=trip_id,
                    wallet_transaction_id=tx.id,
                )
                db.add(award)
                await db.flush()
        except IntegrityError:
            continue  # một request khác vừa thưởng kỳ này — bỏ qua, không thưởng trùng
        awarded.append(award)
        log_event(
            logger,
            "incentive_awarded",
            driver_id=str(driver_id),
            program=p.program.code,
            period=p.period.key,
            amount=str(p.program.reward),
        )
    return awarded


async def history(db: AsyncSession, driver_id: uuid.UUID, limit: int = 30) -> list[IncentiveAward]:
    stmt = (
        select(IncentiveAward)
        .where(IncentiveAward.driver_id == driver_id)
        .order_by(IncentiveAward.created_at.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


def total(awards: list[IncentiveAward]) -> Decimal:
    return sum((a.amount for a in awards), Decimal("0"))
