import hashlib
import logging
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES, TimeBand, UserRole, UserStatus
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.logging import log_event
from app.core.money import round_to, vnd
from app.core.phone import normalize_phone
from app.core.timeutil import ensure_utc
from app.domains.pricing import service as pricing_service
from app.domains.pricing.constants import FareRule
from app.domains.promotions.models import (
    Promotion,
    PromotionRedemption,
    ReferralReward,
    VoucherTransfer,
)
from app.domains.trips.models import Trip
from app.domains.users.models import User

logger = logging.getLogger("goan.promotions")

ACTIVE_REDEMPTION = ("reserved", "applied")
OWNED_KINDS = ("reward", "member")
PARTY = "party"
TERMS = (
    "title",
    "description",
    "percent_off",
    "amount_off",
    "max_discount",
    "a_price",
    "b_price_per_km",
    "min_fare",
    "min_distance_km",
    "starts_at",
    "ends_at",
    "total_limit",
    "per_user_limit",
    "first_trip_only",
    "featured",
    "level",
    "purpose",
    "conditions_note",
)


def seal(promo: Promotion) -> str:
    return hashlib.sha256(repr([getattr(promo, k) for k in TERMS]).encode()).hexdigest()


def normalize(code: str) -> str:
    return "".join(code.split()).upper()


def referral_code_for(user_id: uuid.UUID) -> str:
    return "GA" + hashlib.sha256(f"goan-ref:{user_id}".encode()).hexdigest()[:6].upper()


def is_price_voucher(promo: Promotion) -> bool:
    return promo.a_price is not None or promo.b_price_per_km is not None


def compute_discount(
    promo: Promotion,
    fare: Decimal,
    *,
    rule: FareRule | None = None,
    distance_km: Decimal | None = None,
    time_band: TimeBand = TimeBand.NORMAL,
) -> Decimal:
    if is_price_voucher(promo):
        if rule is None or rule.tariff is None or distance_km is None:
            return Decimal("0")
        mine = replace(
            rule.tariff,
            a_price=promo.a_price if promo.a_price is not None else rule.tariff.a_price,
            b_price_per_km=(
                promo.b_price_per_km
                if promo.b_price_per_km is not None
                else rule.tariff.b_price_per_km
            ),
        )
        d = pricing_service.tariff_fare(
            rule.tariff, distance_km, time_band
        ) - pricing_service.tariff_fare(mine, distance_km, time_band)
        d = round_to(d, settings.FARE_ROUND_TO)
    elif promo.percent_off:
        d = round_to(fare * Decimal(promo.percent_off) / Decimal(100), settings.FARE_ROUND_TO)
        if promo.max_discount is not None:
            d = min(d, promo.max_discount)
    else:
        d = promo.amount_off or Decimal("0")
    return vnd(max(Decimal("0"), min(d, fare)))


async def window_error(
    db: AsyncSession, promo: Promotion, rule: FareRule | None, now: datetime
) -> str | None:
    if promo.kind != "public":
        return None
    kind = rule.table_kind if rule is not None and rule.tariff is not None else None
    if kind is None:
        table = await pricing_service.current_table(db, now)
        kind = table.kind if table is not None else None
    if kind == "standard":
        return "Voucher chỉ áp dụng trong thời gian chương trình giá ưu đãi"
    if kind is None and is_price_voucher(promo):
        return "Voucher giá chưa áp dụng được lúc này"
    return None


async def ensure_referral_promotion(db: AsyncSession, user: User) -> Promotion:
    code = referral_code_for(user.id)
    text = f"Bạn mới giảm {int(settings.REFERRAL_FRIEND_DISCOUNT):,}đ chuyến đầu tiên.".replace(
        ",", "."
    )
    promo = (await db.execute(select(Promotion).where(Promotion.code == code))).scalar_one_or_none()
    if promo is not None:
        if promo.amount_off != settings.REFERRAL_FRIEND_DISCOUNT:
            promo.amount_off = settings.REFERRAL_FRIEND_DISCOUNT
            promo.description = text
            await db.flush()
        return promo
    promo = Promotion(
        code=code,
        kind="referral",
        title="Mã giới thiệu bạn bè",
        description=text,
        amount_off=settings.REFERRAL_FRIEND_DISCOUNT,
        first_trip_only=True,
        per_user_limit=1,
        owner_user_id=user.id,
    )
    try:
        async with db.begin_nested():
            db.add(promo)
            await db.flush()
    except IntegrityError:
        promo = (await db.execute(select(Promotion).where(Promotion.code == code))).scalar_one()
    return promo


async def _settled_trip_count(db: AsyncSession, rider_id: uuid.UUID) -> int:
    stmt = select(func.count(Trip.id)).where(
        Trip.rider_id == rider_id, Trip.status.in_(SETTLED_TRIP_STATUSES)
    )
    return int((await db.execute(stmt)).scalar_one())


async def _first_trip_promo_in_use(db: AsyncSession, rider_id: uuid.UUID) -> bool:
    stmt = (
        select(func.count(PromotionRedemption.id))
        .join(Promotion, Promotion.id == PromotionRedemption.promotion_id)
        .where(
            PromotionRedemption.rider_id == rider_id,
            PromotionRedemption.status.in_(ACTIVE_REDEMPTION),
            Promotion.first_trip_only.is_(True),
        )
    )
    return int((await db.execute(stmt)).scalar_one()) > 0


def _is_real_trip(trip: Trip, km: Decimal, minutes: int) -> bool:
    if trip.hourly_tariff is not None:
        return minutes >= settings.REFERRAL_MIN_TRIP_MINUTES
    return km >= settings.REFERRAL_MIN_TRIP_KM and minutes >= settings.REFERRAL_MIN_TRIP_MINUTES


async def used_count(
    db: AsyncSession, promo_id: uuid.UUID, rider_id: uuid.UUID | None = None
) -> int:
    stmt = select(func.count(PromotionRedemption.id)).where(
        PromotionRedemption.promotion_id == promo_id,
        PromotionRedemption.status.in_(ACTIVE_REDEMPTION),
    )
    if rider_id is not None:
        stmt = stmt.where(PromotionRedemption.rider_id == rider_id)
    return int((await db.execute(stmt)).scalar_one())


async def budget_used(
    db: AsyncSession, promo_id: uuid.UUID, *, besides: uuid.UUID | None = None
) -> Decimal:
    stmt = select(func.coalesce(func.sum(PromotionRedemption.discount_amount), 0)).where(
        PromotionRedemption.promotion_id == promo_id,
        PromotionRedemption.status.in_(ACTIVE_REDEMPTION),
    )
    if besides is not None:
        stmt = stmt.where(PromotionRedemption.trip_id != besides)
    return vnd(await db.scalar(stmt) or 0)


async def _within_budget(
    db: AsyncSession, promo: Promotion, discount: Decimal, *, besides: uuid.UUID | None = None
) -> Decimal:
    if promo.budget is None:
        return discount
    left = promo.budget - await budget_used(db, promo.id, besides=besides)
    return vnd(max(Decimal("0"), min(discount, left)))


async def lock_promotion(db: AsyncSession, promo_id: uuid.UUID) -> Promotion:
    return (
        await db.execute(
            select(Promotion)
            .where(Promotion.id == promo_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


async def eligibility_error(
    db: AsyncSession,
    promo: Promotion,
    rider: User,
    fare: Decimal | None,
    *,
    now: datetime | None = None,
    rule: FareRule | None = None,
    distance_km: Decimal | None = None,
) -> str | None:
    now = now or datetime.now(timezone.utc)
    if promo.approval_status != "approved":
        return "Mã chưa được duyệt" if promo.approval_status == "pending" else "Mã không hợp lệ"
    if not promo.is_active:
        return "Mã đã ngừng áp dụng"
    if promo.starts_at and ensure_utc(promo.starts_at) > now:
        return "Mã chưa đến thời gian áp dụng"
    if promo.ends_at and ensure_utc(promo.ends_at) < now:
        return "Mã đã hết hạn"
    if promo.kind == "referral" and promo.owner_user_id == rider.id:
        return "Đây là mã giới thiệu của chính bạn — gửi cho bạn bè dùng nhé"
    if promo.kind in OWNED_KINDS and promo.owner_user_id != rider.id:
        return "Mã này không thuộc tài khoản của bạn"
    if promo.first_trip_only and (
        await _settled_trip_count(db, rider.id) > 0 or await _first_trip_promo_in_use(db, rider.id)
    ):
        return "Mã chỉ dành cho chuyến đầu tiên"
    if await used_count(db, promo.id, rider.id) >= promo.per_user_limit:
        return "Bạn đã dùng hết lượt của mã này"
    if promo.total_limit is not None and await used_count(db, promo.id) >= promo.total_limit:
        return "Mã đã hết lượt"
    if promo.budget is not None and await budget_used(db, promo.id) >= promo.budget:
        return "Ngân sách của tiệc này đã dùng hết"
    if fare is not None and fare < promo.min_fare:
        return f"Áp dụng cho chuyến từ {int(promo.min_fare):,}đ".replace(",", ".")
    if (
        distance_km is not None
        and promo.min_distance_km is not None
        and distance_km < promo.min_distance_km
    ):
        return f"Áp dụng cho chuyến từ {promo.min_distance_km.normalize():f} km".replace(".", ",")
    return await window_error(db, promo, rule, now)


async def find(db: AsyncSession, code: str) -> Promotion | None:
    return (
        await db.execute(select(Promotion).where(Promotion.code == normalize(code)))
    ).scalar_one_or_none()


@dataclass
class Quote:
    promotion: Promotion
    discount: Decimal


async def quote(
    db: AsyncSession,
    rider: User,
    code: str,
    fare: Decimal,
    *,
    distance_km: Decimal | None = None,
    time_band: TimeBand | None = None,
    rule: FareRule | None = None,
    hourly: bool = False,
) -> Quote:
    promo = await find(db, code)
    if promo is None:
        raise AppError("Mã khuyến mãi không đúng")
    if hourly and (is_price_voucher(promo) or promo.min_distance_km is not None):
        raise AppError("Mã này tính theo km, không dùng cho thuê theo giờ")
    if hourly and promo.budget is not None:
        raise AppError("Mã của tiệc chỉ dùng cho chuyến lái xe về")
    now = datetime.now(timezone.utc)
    band = time_band or await pricing_service.resolve_time_band_db(db, now)
    if rule is None and is_price_voucher(promo):
        rule = await pricing_service.get_fare_rule(db, band, at=now)
    err = await eligibility_error(db, promo, rider, fare, rule=rule, distance_km=distance_km)
    if err:
        raise AppError(err)
    discount = compute_discount(promo, fare, rule=rule, distance_km=distance_km, time_band=band)
    return Quote(promo, await _within_budget(db, promo, discount))


async def _lock_code(db: AsyncSession, code: str) -> None:
    await db.execute(
        select(Promotion.id).where(Promotion.code == normalize(code)).with_for_update()
    )


async def reserve(db: AsyncSession, rider: User, trip: Trip, code: str) -> Quote:
    await _lock_code(db, code)
    rule = await pricing_service.get_fare_rule(db, trip.time_band, table_id=trip.fare_table_id)
    q = await quote(
        db,
        rider,
        code,
        trip.estimated_fare or Decimal("0"),
        distance_km=trip.distance_km,
        time_band=trip.time_band,
        rule=rule if rule.tariff is not None else None,
        hourly=trip.hourly_tariff is not None,
    )
    db.add(
        PromotionRedemption(
            promotion_id=q.promotion.id,
            rider_id=rider.id,
            trip_id=trip.id,
            status="reserved",
            discount_amount=q.discount,
        )
    )
    trip.promo_code = q.promotion.code
    trip.discount_amount = q.discount
    return q


async def _redemption(db: AsyncSession, trip_id: uuid.UUID) -> PromotionRedemption | None:
    return (
        await db.execute(select(PromotionRedemption).where(PromotionRedemption.trip_id == trip_id))
    ).scalar_one_or_none()


async def _promo_of(db: AsyncSession, red: PromotionRedemption) -> Promotion | None:
    promo = await db.get(Promotion, red.promotion_id)
    if promo is None or promo.budget is None:
        return promo
    return await lock_promotion(db, promo.id)


async def _final_discount(
    db: AsyncSession, trip: Trip, promo: Promotion | None, fare: Decimal, km: Decimal, minutes: int
) -> Decimal:
    if promo is None or fare < promo.min_fare:
        return Decimal("0")
    if promo.first_trip_only and not _is_real_trip(trip, km, minutes):
        return Decimal("0")
    rule = (
        await pricing_service.get_fare_rule(db, trip.time_band, table_id=trip.fare_table_id)
        if trip.fare_table_id is not None
        else None
    )
    discount = compute_discount(promo, fare, rule=rule, distance_km=km, time_band=trip.time_band)
    return await _within_budget(db, promo, discount, besides=trip.id)


async def discount_due(
    db: AsyncSession, trip: Trip, fare: Decimal, km: Decimal, minutes: int
) -> Decimal:
    red = await _redemption(db, trip.id)
    if red is None or red.status != "reserved":
        return trip.discount_amount or Decimal("0")
    promo = await _promo_of(db, red)
    discount = await _final_discount(db, trip, promo, fare, km, minutes)
    if promo is not None and promo.budget is not None:
        red.discount_amount = max(red.discount_amount, discount)
    return discount


async def apply_on_complete(db: AsyncSession, trip: Trip) -> Decimal:
    red = await _redemption(db, trip.id)
    if red is None or red.status != "reserved":
        return trip.discount_amount or Decimal("0")
    promo = await _promo_of(db, red)
    fare = trip.final_fare or Decimal("0")
    km, minutes = trip.distance_km or Decimal("0"), trip.duration_minutes or 0
    discount = await _final_discount(db, trip, promo, fare, km, minutes)
    real = _is_real_trip(trip, km, minutes)
    unused = promo is not None and promo.kind in OWNED_KINDS and fare < promo.min_fare
    red.status = "released" if unused else "applied"
    red.discount_amount = discount
    trip.discount_amount = discount
    if promo is not None and promo.first_trip_only and discount > 0 and trip.driver_id is not None:
        await _watch_first_trip_promos(db, trip)
    if promo is not None and promo.kind == "referral" and promo.owner_user_id is not None and real:
        await _reward_referrer(db, promo.owner_user_id, trip)
    return discount


async def _watch_first_trip_promos(db: AsyncSession, trip: Trip) -> None:
    from app.core.constants import FraudType
    from app.domains.fraud import guards as fraud_guards

    since = datetime.now(timezone.utc) - timedelta(hours=24)
    stmt = (
        select(func.count(func.distinct(PromotionRedemption.rider_id)))
        .join(Promotion, Promotion.id == PromotionRedemption.promotion_id)
        .join(Trip, Trip.id == PromotionRedemption.trip_id)
        .where(
            Trip.driver_id == trip.driver_id,
            Promotion.first_trip_only.is_(True),
            PromotionRedemption.status == "applied",
            PromotionRedemption.discount_amount > 0,
            Trip.requested_at >= since,
        )
    )
    riders = int((await db.execute(stmt)).scalar_one())
    if riders >= settings.FIRST_TRIP_PROMO_RIDERS_PER_DRIVER_DAY and trip.driver_id is not None:
        await fraud_guards.open_review(
            db,
            driver_id=trip.driver_id,
            kind=FraudType.PROMO_ABUSE,
            reason="Tài xế chở nhiều khách mới dùng mã chuyến đầu trong 24 giờ",
            score=0.6,
            trip_id=trip.id,
            first_trip_riders_24h=riders,
        )


async def _reward_referrer(db: AsyncSession, referrer_id: uuid.UUID, trip: Trip) -> None:
    exists = (
        await db.execute(
            select(ReferralReward.id).where(ReferralReward.referred_user_id == trip.rider_id)
        )
    ).first()
    if exists:
        return
    from app.core.constants import UserRole, UserStatus

    referrer = await db.get(User, referrer_id)
    if (
        referrer is None
        or referrer.role is not UserRole.RIDER
        or referrer.status is not UserStatus.ACTIVE
    ):
        log_event(
            logger,
            "referral_reward_skipped",
            referrer_id=str(referrer_id),
            reason="referrer_not_eligible",
        )
        return
    month_ago = datetime.now(timezone.utc) - timedelta(days=30)
    given = int(
        (
            await db.execute(
                select(func.count(ReferralReward.id)).where(
                    ReferralReward.referrer_user_id == referrer_id,
                    ReferralReward.created_at >= month_ago,
                )
            )
        ).scalar_one()
    )
    if given >= settings.REFERRAL_MAX_REWARDS_PER_MONTH:
        log_event(
            logger, "referral_reward_skipped", referrer_id=str(referrer_id), reason="monthly_cap"
        )
        return
    voucher = Promotion(
        code="TH" + uuid.uuid4().hex[:8].upper(),
        kind="reward",
        title="Quà giới thiệu bạn bè",
        description="Cảm ơn bạn đã giới thiệu GoAn. Dùng cho chuyến bất kỳ.",
        amount_off=settings.REFERRAL_REWARD,
        per_user_limit=1,
        owner_user_id=referrer_id,
        ends_at=datetime.now(timezone.utc) + timedelta(days=settings.REFERRAL_REWARD_VALID_DAYS),
    )
    db.add(voucher)
    await db.flush()
    db.add(
        ReferralReward(
            referrer_user_id=referrer_id,
            referred_user_id=trip.rider_id,
            trip_id=trip.id,
            reward_promotion_id=voucher.id,
        )
    )
    log_event(logger, "referral_rewarded", referrer_id=str(referrer_id), trip_id=str(trip.id))


async def release(db: AsyncSession, trip: Trip) -> None:
    red = await _redemption(db, trip.id)
    if red is not None and red.status == "reserved":
        red.status = "released"
        trip.discount_amount = Decimal("0")


async def _budgeted(
    db: AsyncSession, trip: Trip, status: str
) -> tuple[PromotionRedemption, Promotion] | None:
    if trip.promo_code is None:
        return None
    red = await _redemption(db, trip.id)
    promo = await _promo_of(db, red) if red is not None and red.status == status else None
    return (
        (red, promo) if red is not None and promo is not None and promo.budget is not None else None
    )


async def prepaid_by_host(db: AsyncSession, trip: Trip) -> bool:
    if trip.promo_code is None:
        return False
    promo = await find(db, trip.promo_code)
    return promo is not None and promo.budget is not None


async def let_go(db: AsyncSession, trip: Trip) -> None:
    if await _budgeted(db, trip, "reserved") is not None:
        await release(db, trip)


async def resize(db: AsyncSession, trip: Trip) -> None:
    held = await _budgeted(db, trip, "reserved")
    if held is None:
        return
    red, promo = held
    wanted = compute_discount(promo, trip.estimated_fare or Decimal("0"))
    red.discount_amount = await _within_budget(db, promo, wanted, besides=trip.id)
    trip.discount_amount = red.discount_amount


async def hold_again(db: AsyncSession, trip: Trip, *, by_staff: bool = False) -> None:
    held = await _budgeted(db, trip, "released")
    if held is None:
        return
    red, promo = held
    rider = await db.get_one(User, trip.rider_id)
    error = await eligibility_error(db, promo, rider, trip.estimated_fare)
    wanted = compute_discount(promo, trip.estimated_fare or Decimal("0"))
    discount = await _within_budget(db, promo, wanted)
    if not error and discount < min(wanted, red.discount_amount):
        error = "Ngân sách tiệc không còn đủ cho chuyến này"
    if error and by_staff:
        raise ConflictError(
            f"Mã tiệc {promo.code} của chuyến này không dùng lại được. "
            "Gọi khách đặt chuyến mới rồi gán tài xế"
        )
    if error:
        raise ConflictError(f"{error}. Bạn đặt chuyến mới giúp GoAn nhé")
    red.status, red.discount_amount = "reserved", discount
    trip.discount_amount = red.discount_amount


async def wallet_for(db: AsyncSession, rider: User) -> list[tuple[Promotion, str | None]]:
    now = datetime.now(timezone.utc)
    stmt = (
        select(Promotion)
        .where(
            Promotion.is_active.is_(True),
            (
                (Promotion.kind == "public")
                | (Promotion.kind.in_(OWNED_KINDS) & (Promotion.owner_user_id == rider.id))
            ),
        )
        .where(Promotion.approval_status == "approved")
        .order_by(Promotion.level.desc(), Promotion.created_at.desc())
    )
    out = []
    for p in (await db.execute(stmt)).scalars().all():
        if p.ends_at and ensure_utc(p.ends_at) < now:
            continue
        out.append((p, await eligibility_error(db, p, rider, None, now=now)))
    return out


async def referral_summary(db: AsyncSession, user: User) -> tuple[str, int]:
    promo = await ensure_referral_promotion(db, user)
    await db.commit()
    count = int(
        (
            await db.execute(
                select(func.count(ReferralReward.id)).where(
                    ReferralReward.referrer_user_id == user.id
                )
            )
        ).scalar_one()
    )
    return promo.code, count


async def today_for(
    db: AsyncSession, rider: User
) -> list[tuple[Promotion, str | None, int | None]]:
    now = datetime.now(timezone.utc)
    stmt = (
        select(Promotion)
        .where(
            Promotion.is_active.is_(True),
            Promotion.kind == "public",
            Promotion.featured.is_(True),
            Promotion.approval_status == "approved",
        )
        .order_by(Promotion.ends_at.asc().nulls_last(), Promotion.created_at.desc())
    )
    out = []
    for p in (await db.execute(stmt)).scalars().all():
        if p.starts_at and ensure_utc(p.starts_at) > now:
            continue
        if p.ends_at and ensure_utc(p.ends_at) < now:
            continue
        remaining = None
        if p.total_limit is not None:
            remaining = max(0, p.total_limit - await used_count(db, p.id))
            if remaining == 0:
                continue
        out.append((p, await eligibility_error(db, p, rider, None, now=now), remaining))
    return out[:10]


@dataclass
class Lookup:
    promotion: Promotion
    status: str
    personal: bool
    owned: bool | None
    usable: bool
    reason: str | None
    transferable: bool


def status_of(p: Promotion, now: datetime) -> str:
    if p.approval_status != "approved":
        return "pending" if p.approval_status == "pending" else "inactive"
    if not p.is_active:
        return "inactive"
    if p.starts_at and ensure_utc(p.starts_at) > now:
        return "upcoming"
    if p.ends_at and ensure_utc(p.ends_at) < now:
        return "expired"
    return "active"


async def transfer_error(db: AsyncSession, p: Promotion, user: User, now: datetime) -> str | None:
    if p.kind != "reward":
        return "Chỉ chuyển được voucher cá nhân"
    if p.owner_user_id != user.id:
        return "Voucher này không thuộc tài khoản của bạn"
    if status_of(p, now) not in ("active", "upcoming"):
        return "Voucher đã hết hạn hoặc ngừng áp dụng"
    if await used_count(db, p.id) > 0:
        return "Voucher đã được dùng, không chuyển được"
    if p.transfer_count >= settings.VOUCHER_MAX_TRANSFERS:
        return f"Voucher đã chuyển đủ {settings.VOUCHER_MAX_TRANSFERS} lần"
    return None


async def lookup(db: AsyncSession, code: str, user: User | None) -> Lookup:
    p = await find(db, code)
    if p is None or p.approval_status != "approved" or p.kind == "referral" and user is None:
        raise NotFoundError("Không tìm thấy mã")
    now = datetime.now(timezone.utc)
    status = status_of(p, now)
    personal = p.kind in OWNED_KINDS
    if user is None:
        reason = None if status == "active" else "Mã chưa hoặc không còn áp dụng"
        if personal and status == "active":
            reason = "Voucher cá nhân — chỉ chủ voucher dùng được"
        return Lookup(p, status, personal, None, reason is None, reason, False)
    owned = p.owner_user_id == user.id if personal or p.kind == "referral" else False
    if user.role is UserRole.DRIVER:
        reason = (
            "Voucher áp cho chuyến của khách — bạn có thể chuyển cho khách dùng"
            if owned
            else "Mã áp cho chuyến của khách"
        )
        usable = False
    else:
        reason = await eligibility_error(db, p, user, None, now=now)
        usable = reason is None
    return Lookup(
        p, status, personal, owned, usable, reason, await transfer_error(db, p, user, now) is None
    )


async def my_vouchers(db: AsyncSession, user: User) -> list[Promotion]:
    rows = await db.execute(
        select(Promotion)
        .where(Promotion.kind.in_(OWNED_KINDS), Promotion.owner_user_id == user.id)
        .order_by(Promotion.level.desc(), Promotion.created_at.desc())
    )
    return list(rows.scalars().all())


async def transfer(db: AsyncSession, user: User, code: str, phone: str) -> Promotion:
    await _lock_code(db, code)
    p = await find(db, code)
    if p is None:
        raise NotFoundError("Không tìm thấy mã")
    now = datetime.now(timezone.utc)
    err = await transfer_error(db, p, user, now)
    if err:
        raise AppError(err)
    target = (
        await db.execute(
            select(User)
            .where(User.phone == normalize_phone(phone))
            .order_by((User.role == user.role).desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if target is None or target.status != UserStatus.ACTIVE:
        raise NotFoundError("Không tìm thấy tài khoản GoAn với số điện thoại này")
    if target.id == user.id:
        raise AppError("Không thể chuyển cho chính mình")
    p.owner_user_id = target.id
    p.transfer_count += 1
    db.add(VoucherTransfer(promotion_id=p.id, from_user_id=user.id, to_user_id=target.id))
    await db.flush()
    log_event(logger, "voucher_transferred", promotion_id=str(p.id), to_user_id=str(target.id))
    return p
