import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import ColumnElement, Select, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import MemberTier, settings
from app.core.constants import SETTLED_TRIP_STATUSES, UserRole
from app.core.exceptions import AppError, ConflictError
from app.core.logging import log_event
from app.core.money import vnd
from app.core.timeutil import ensure_utc
from app.domains.loyalty.models import RiderOrder
from app.domains.promotions.models import Promotion
from app.domains.trips.hourly import HOURLY
from app.domains.trips.models import Trip
from app.domains.users.models import User

logger = logging.getLogger("goan.loyalty")

GIFT = "gift_card"
PARTY = "party"
PARTY_REFUND = "party_refund"
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def random_code(n: int) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(n))


def dong(amount: Decimal) -> str:
    return f"{int(amount):,}đ".replace(",", ".")


def prepaid_codes() -> Select[tuple[str]]:
    return (
        select(Promotion.code)
        .join(RiderOrder, RiderOrder.promotion_id == Promotion.id)
        .where(RiderOrder.kind.in_((GIFT, PARTY)))
    )


def given_away() -> ColumnElement[Decimal]:
    return case(
        (Trip.promo_code.in_(prepaid_codes()), 0), else_=func.coalesce(Trip.discount_amount, 0)
    )


@dataclass
class Rank:
    tier: MemberTier
    trips: int
    next_tier: MemberTier | None


async def rank_of(db: AsyncSession, user_id: uuid.UUID) -> Rank:
    since = datetime.now(timezone.utc) - timedelta(days=settings.MEMBER_WINDOW_DAYS)
    trips = int(
        await db.scalar(
            select(func.count(Trip.id)).where(
                Trip.rider_id == user_id,
                Trip.status.in_(SETTLED_TRIP_STATUSES),
                or_(
                    and_(
                        Trip.service == HOURLY,
                        Trip.duration_minutes >= settings.REFERRAL_MIN_TRIP_MINUTES,
                    ),
                    Trip.distance_km >= settings.REFERRAL_MIN_TRIP_KM,
                ),
                Trip.requested_at >= since,
            )
        )
        or 0
    )
    tier, following = settings.MEMBER_TIERS[0], None
    for t in settings.MEMBER_TIERS:
        if trips >= t.min_trips:
            tier = t
        else:
            following = t
            break
    return Rank(tier, trips, following)


async def has_priority_support(db: AsyncSession, user: User) -> bool:
    return user.role is UserRole.RIDER and (await rank_of(db, user.id)).tier.priority_support


def store_open() -> bool:
    return bool(
        settings.RIDER_STORE_OPEN
        and settings.BANK_BIN
        and settings.BANK_ACCOUNT_NO
        and settings.BANK_WEBHOOK_KEY
    )


async def active_membership(db: AsyncSession, user_id: uuid.UUID) -> Promotion | None:
    return await db.scalar(
        select(Promotion)
        .where(
            Promotion.kind == "member",
            Promotion.owner_user_id == user_id,
            Promotion.is_active.is_(True),
            Promotion.ends_at > datetime.now(timezone.utc),
        )
        .order_by(Promotion.ends_at.desc())
        .limit(1)
    )


async def create_order(
    db: AsyncSession, user: User, kind: str, amount: Decimal | None
) -> RiderOrder:
    if not store_open():
        raise ConflictError("GoAn chưa mở bán mục này")
    if kind == GIFT:
        if amount is None or vnd(amount) not in settings.GIFT_CARD_AMOUNTS:
            raise AppError("Mệnh giá thẻ không hợp lệ")
        price = vnd(amount)
    else:
        price = vnd(settings.MEMBERSHIP_PRICE)
        if await active_membership(db, user.id) is not None:
            raise ConflictError("Gói hội viên của bạn còn hạn. Hết hạn rồi mua tiếp nhé")
    waiting = await db.scalar(
        select(RiderOrder)
        .where(
            RiderOrder.user_id == user.id,
            RiderOrder.kind == kind,
            RiderOrder.amount == price,
            RiderOrder.status == "pending",
            RiderOrder.created_at >= datetime.now(timezone.utc) - timedelta(days=1),
        )
        .limit(1)
    )
    if waiting is not None:
        return waiting
    order = RiderOrder(user_id=user.id, kind=kind, amount=price, code="MH" + random_code(6))
    db.add(order)
    await db.commit()
    return order


PAID_TEXTS = {
    GIFT: ("Thẻ quà tặng đã sẵn sàng", "Mở app để dùng hoặc gửi tặng."),
    PARTY: ("Gói tiệc đã sẵn sàng", "Mở app để lấy mã QR gửi khách."),
}
MEMBER_TEXT = ("Bạn đã là hội viên GoAn", "Ưu đãi áp dụng từ chuyến tới.")


async def paid_data(db: AsyncSession, order: RiderOrder) -> dict[str, str]:
    from app.domains.parties.models import Party

    party_id = await db.scalar(select(Party.id).where(Party.order_id == order.id))
    return {"type": "order_paid"} | ({"party_id": str(party_id)} if party_id else {})


async def pay_order(db: AsyncSession, code: str, amount: Decimal) -> RiderOrder | None:
    order = await db.scalar(
        select(RiderOrder)
        .where(RiderOrder.code == code)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None or order.status != "pending" or amount < order.amount:
        return None
    now = datetime.now(timezone.utc)
    if order.kind == PARTY:
        from app.domains.parties import service as parties

        party_promo = await parties.voucher_for(db, order, now)
        if party_promo is None:
            return None
        promo = party_promo
    elif order.kind == GIFT:
        value = dong(order.amount)
        promo = Promotion(
            code="QT" + random_code(8),
            kind="reward",
            title=f"Thẻ quà tặng {value}",
            description="Dùng một lần cho một chuyến. Tặng được cho người khác qua số điện thoại.",
            amount_off=order.amount,
            min_fare=order.amount,
            per_user_limit=1,
            total_limit=1,
            owner_user_id=order.user_id,
            ends_at=now + timedelta(days=settings.GIFT_CARD_VALID_DAYS),
        )
    else:
        assert order.user_id is not None
        current = await active_membership(db, order.user_id)
        start = ensure_utc(current.ends_at) if current and current.ends_at else now
        promo = Promotion(
            code="HV" + random_code(8),
            kind="member",
            title="Hội viên GoAn",
            description=f"Giảm {settings.MEMBERSHIP_PERCENT}% mỗi chuyến, "
            f"tối đa {dong(settings.MEMBERSHIP_MAX_DISCOUNT)}, "
            f"{settings.MEMBERSHIP_TRIPS} chuyến trong {settings.MEMBERSHIP_DAYS} ngày.",
            percent_off=settings.MEMBERSHIP_PERCENT,
            max_discount=settings.MEMBERSHIP_MAX_DISCOUNT,
            per_user_limit=settings.MEMBERSHIP_TRIPS,
            owner_user_id=order.user_id,
            starts_at=start,
            ends_at=start + timedelta(days=settings.MEMBERSHIP_DAYS),
        )
    db.add(promo)
    await db.flush()
    order.status, order.paid_at, order.promotion_id = "paid", now, promo.id
    log_event(logger, "rider_order_paid", order_id=str(order.id), kind=order.kind)
    return order
