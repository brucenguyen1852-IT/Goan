"""Hạng thành viên tính từ chuyến đã đi; thẻ quà và gói hội viên phát hành thành voucher cá nhân.

Dùng lại hệ thống voucher thay vì làm ví số dư: nền tảng đã thu tiền trước, khi khách dùng thì phần
giảm do nền tảng chịu nên tài xế vẫn nhận đủ, và sổ đối soát không cần thêm loại bút toán.
"""

import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import MemberTier, settings
from app.core.constants import SETTLED_TRIP_STATUSES, UserRole
from app.core.exceptions import AppError, ConflictError
from app.core.logging import log_event
from app.core.money import vnd
from app.core.timeutil import ensure_utc
from app.domains.loyalty.models import RiderOrder
from app.domains.promotions.models import Promotion
from app.domains.trips.models import Trip
from app.domains.users.models import User

logger = logging.getLogger("goan.loyalty")

GIFT = "gift_card"
MEMBERSHIP = "membership"
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _random(n: int) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(n))


def _dong(amount: Decimal) -> str:
    return f"{int(amount):,}đ".replace(",", ".")


# --- Hạng -----------------------------------------------------------------------------


@dataclass
class Rank:
    tier: MemberTier
    trips: int
    next_tier: MemberTier | None


async def rank_of(db: AsyncSession, user_id: uuid.UUID) -> Rank:
    """Hạng theo số chuyến hoàn thành trong 12 tháng gần nhất, tính lúc hỏi nên không bao giờ lệch.

    Chuyến dưới `REFERRAL_MIN_TRIP_KM` không tính, cùng ngưỡng với mã giới thiệu: không thì đặt vài
    chuyến 200 m là lên hạng.
    """
    since = datetime.now(timezone.utc) - timedelta(days=settings.MEMBER_WINDOW_DAYS)
    trips = int(
        await db.scalar(
            select(func.count(Trip.id)).where(
                Trip.rider_id == user_id,
                Trip.status.in_(SETTLED_TRIP_STATUSES),
                Trip.distance_km >= settings.REFERRAL_MIN_TRIP_KM,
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


# --- Cửa hàng ---------------------------------------------------------------------------


def store_open() -> bool:
    """Chỉ bán khi chủ dự án đã bật VÀ tiền về tự khớp được. Thiếu webhook thì khách trả tiền xong
    không nhận được gì."""
    return bool(
        settings.RIDER_STORE_OPEN
        and settings.BANK_BIN
        and settings.BANK_ACCOUNT_NO
        and settings.BANK_WEBHOOK_KEY
    )


async def active_membership(db: AsyncSession, user_id: uuid.UUID) -> Promotion | None:
    """Gói hội viên hết hạn muộn nhất, còn hạn."""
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
        # Giá gói lấy ở máy chủ, không nhận từ app.
        price = vnd(settings.MEMBERSHIP_PRICE)
        if await active_membership(db, user.id) is not None:
            raise ConflictError("Gói hội viên của bạn còn hạn. Hết hạn rồi mua tiếp nhé")
    # Mở lại màn mua thì dùng tiếp đơn đang chờ: mã chuyển khoản không đổi, khách không trả nhầm mã cũ.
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
    order = RiderOrder(user_id=user.id, kind=kind, amount=price, code="MH" + _random(6))
    db.add(order)
    await db.commit()
    return order


async def pay_order(db: AsyncSession, code: str, amount: Decimal) -> RiderOrder | None:
    """Tiền đã về với mã đơn này: phát hành voucher. Trả None khi không khớp (webhook ghi lại để xử lý tay).

    Không xét đơn đã cũ hay cửa hàng đã đóng: tiền đã nhận thì phải giao hàng. Trả thiếu thì không
    phát hành. Đơn đã giao rồi mà có thêm tiền thì cũng để người xem lại, không phát hành lần hai.
    """
    order = await db.scalar(select(RiderOrder).where(RiderOrder.code == code).with_for_update())
    if order is None or order.status != "pending" or amount < order.amount:
        return None
    now = datetime.now(timezone.utc)
    if order.kind == GIFT:
        value = _dong(order.amount)
        promo = Promotion(
            code="QT" + _random(8),
            kind="reward",
            title=f"Thẻ quà tặng {value}",
            description="Dùng một lần cho một chuyến. Tặng được cho người khác qua số điện thoại.",
            amount_off=order.amount,
            # Chuyến phải từ mệnh giá trở lên: thẻ dùng một lần, không để khách mất phần dư.
            min_fare=order.amount,
            per_user_limit=1,
            total_limit=1,
            owner_user_id=order.user_id,
            ends_at=now + timedelta(days=settings.GIFT_CARD_VALID_DAYS),
        )
    else:
        # Hai đơn cùng được trả (hai máy): gói sau nối tiếp gói trước, khách không mất ngày nào.
        current = await active_membership(db, order.user_id)
        start = ensure_utc(current.ends_at) if current and current.ends_at else now
        promo = Promotion(
            code="HV" + _random(8),
            kind="member",
            title="Hội viên GoAn",
            description=f"Giảm {settings.MEMBERSHIP_PERCENT}% mỗi chuyến, "
            f"tối đa {_dong(settings.MEMBERSHIP_MAX_DISCOUNT)}, "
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
