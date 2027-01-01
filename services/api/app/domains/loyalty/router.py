import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import NotFoundError
from app.database import get_db
from app.deps import get_current_rider
from app.domains.loyalty import service
from app.domains.loyalty.models import RiderOrder
from app.domains.payments.vietqr import vietqr_url
from app.domains.promotions import service as promo_service
from app.domains.promotions.models import Promotion
from app.domains.users.models import User

router = APIRouter(prefix="/membership", tags=["membership"])


class TierOut(BaseModel):
    key: str
    name: str
    min_trips: int
    scheduled_trips: int
    priority_support: bool


class RankOut(BaseModel):
    tier: str
    trips: int
    window_days: int
    next_tier: str | None
    trips_to_next: int
    tiers: list[TierOut]


class PlanOut(BaseModel):
    price: Decimal
    days: int
    percent: int
    max_discount: Decimal
    trips: int


class ActivePlanOut(BaseModel):
    code: str
    starts_at: datetime | None
    ends_at: datetime | None
    trips_left: int


class StoreOut(BaseModel):
    open: bool
    gift_amounts: list[Decimal]
    gift_valid_days: int
    plan: PlanOut
    membership: ActivePlanOut | None


class OrderIn(BaseModel):
    kind: Literal["gift_card", "membership"]
    amount: Decimal | None = None


class OrderOut(BaseModel):
    id: uuid.UUID
    kind: str
    amount: Decimal
    status: str
    transfer_note: str
    bank_bin: str
    account_no: str
    account_name: str
    qr_image_url: str
    voucher_code: str | None
    created_at: datetime


async def _order_out(db: AsyncSession, o: RiderOrder) -> OrderOut:
    promo = await db.get(Promotion, o.promotion_id) if o.promotion_id else None
    note = f"GOAN {o.code}"
    return OrderOut(
        id=o.id,
        kind=o.kind,
        amount=o.amount,
        status=o.status,
        transfer_note=note,
        bank_bin=settings.BANK_BIN,
        account_no=settings.BANK_ACCOUNT_NO,
        account_name=settings.BANK_ACCOUNT_NAME,
        qr_image_url=vietqr_url(o.amount, note),
        voucher_code=promo.code if promo else None,
        created_at=o.created_at,
    )


@router.get("/rank", response_model=RankOut)
async def my_rank(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> RankOut:
    r = await service.rank_of(db, rider.id)
    return RankOut(
        tier=r.tier.key,
        trips=r.trips,
        window_days=settings.MEMBER_WINDOW_DAYS,
        next_tier=r.next_tier.key if r.next_tier else None,
        trips_to_next=r.next_tier.min_trips - r.trips if r.next_tier else 0,
        tiers=[TierOut(**t.model_dump()) for t in settings.MEMBER_TIERS],
    )


@router.get("/store", response_model=StoreOut)
async def rider_store(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> StoreOut:
    """Thẻ quà tặng và gói hội viên đang bán, kèm gói khách đang có."""
    m = await service.active_membership(db, rider.id)
    left = m.per_user_limit - await promo_service.used_count(db, m.id, rider.id) if m else 0
    return StoreOut(
        open=service.store_open(),
        gift_amounts=list(settings.GIFT_CARD_AMOUNTS),
        gift_valid_days=settings.GIFT_CARD_VALID_DAYS,
        plan=PlanOut(
            price=settings.MEMBERSHIP_PRICE,
            days=settings.MEMBERSHIP_DAYS,
            percent=settings.MEMBERSHIP_PERCENT,
            max_discount=settings.MEMBERSHIP_MAX_DISCOUNT,
            trips=settings.MEMBERSHIP_TRIPS,
        ),
        membership=ActivePlanOut(
            code=m.code, starts_at=m.starts_at, ends_at=m.ends_at, trips_left=max(0, left)
        )
        if m
        else None,
    )


@router.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def create_rider_order(
    payload: OrderIn, rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> OrderOut:
    """Tạo đơn, trả về thông tin chuyển khoản. Voucher chỉ phát hành khi ngân hàng báo tiền đã về."""
    return await _order_out(db, await service.create_order(db, rider, payload.kind, payload.amount))


@router.get("/orders", response_model=list[OrderOut])
async def my_rider_orders(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> list[OrderOut]:
    rows = await db.scalars(
        select(RiderOrder)
        .where(RiderOrder.user_id == rider.id, RiderOrder.kind != service.PARTY)
        .order_by(RiderOrder.created_at.desc())
        .limit(50)
    )
    return [await _order_out(db, o) for o in rows]


@router.get("/orders/{order_id}", response_model=OrderOut)
async def get_rider_order(
    order_id: uuid.UUID,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    """App hỏi lại định kỳ trong lúc khách chuyển khoản."""
    o = await db.get(RiderOrder, order_id)
    if o is None or o.user_id != rider.id:
        raise NotFoundError("Không tìm thấy đơn")
    return await _order_out(db, o)
