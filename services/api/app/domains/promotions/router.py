from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, NotFoundError
from app.database import get_db
from app.deps import get_current_rider, require_permission
from app.domains.iam.models import StaffUser
from app.domains.promotions import service
from app.domains.promotions.models import Promotion
from app.domains.users.models import User

router = APIRouter(prefix="/promotions", tags=["promotions"])
ops_router = APIRouter(prefix="/ops/promotions", tags=["ops-promotions"])


class PromotionOut(BaseModel):
    code: str
    kind: str
    title: str
    description: str | None
    percent_off: int | None
    amount_off: Decimal | None
    max_discount: Decimal | None
    min_fare: Decimal
    starts_at: datetime | None = None
    ends_at: datetime | None
    first_trip_only: bool
    featured: bool = False
    remaining: int | None = None
    usable: bool = True
    reason: str | None = None


def _out(p: Promotion, reason: str | None = None, remaining: int | None = None) -> PromotionOut:
    return PromotionOut(
        code=p.code,
        kind=p.kind,
        title=p.title,
        description=p.description,
        percent_off=p.percent_off,
        amount_off=p.amount_off,
        max_discount=p.max_discount,
        min_fare=p.min_fare,
        starts_at=p.starts_at,
        ends_at=p.ends_at,
        first_trip_only=p.first_trip_only,
        featured=bool(p.featured),
        remaining=remaining,
        usable=reason is None,
        reason=reason,
    )


class CheckRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    fare: Decimal = Field(ge=0)


class CheckOut(BaseModel):
    promotion: PromotionOut
    discount: Decimal
    fare_after: Decimal


class ReferralOut(BaseModel):
    code: str
    friend_discount: Decimal
    reward: Decimal
    reward_valid_days: int
    friends_rewarded: int


@router.get("", response_model=list[PromotionOut])
async def my_promotions(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> list[PromotionOut]:
    """Ưu đãi của khách: mã công khai đang chạy và voucher riêng (kèm lý do nếu chưa dùng được)."""
    return [_out(p, reason) for p, reason in await service.wallet_for(db, rider)]


@router.get("/today", response_model=list[PromotionOut])
async def today_promotions(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> list[PromotionOut]:
    """Voucher hôm nay cho trang chủ app khách (nhân viên chọn trên Console)."""
    return [
        _out(p, reason, remaining) for p, reason, remaining in await service.today_for(db, rider)
    ]


@router.post("/check", response_model=CheckOut)
async def check_promotion(
    payload: CheckRequest,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> CheckOut:
    """Thử mã trên giá ước tính để khách thấy số tiền giảm trước khi đặt."""
    q = await service.quote(db, rider, payload.code, payload.fare)
    return CheckOut(
        promotion=_out(q.promotion), discount=q.discount, fare_after=payload.fare - q.discount
    )


@router.get("/referral", response_model=ReferralOut)
async def my_referral(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> ReferralOut:
    """Mã giới thiệu của khách và số bạn đã giới thiệu thành công."""
    code, count = await service.referral_summary(db, rider)
    return ReferralOut(
        code=code,
        friend_discount=settings.REFERRAL_FRIEND_DISCOUNT,
        reward=settings.REFERRAL_REWARD,
        reward_valid_days=settings.REFERRAL_REWARD_VALID_DAYS,
        friends_rewarded=count,
    )


# --- Console: Pricing & Promo (quyền pricing:promo:write) -----------------------------


class PromotionCreate(BaseModel):
    code: str = Field(min_length=3, max_length=32)
    title: str = Field(min_length=3, max_length=120)
    description: str | None = None
    percent_off: int | None = Field(default=None, ge=1, le=100)
    amount_off: Decimal | None = Field(default=None, gt=0)
    max_discount: Decimal | None = Field(default=None, gt=0)
    min_fare: Decimal = Decimal("0")
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    total_limit: int | None = Field(default=None, ge=1)
    per_user_limit: int = Field(default=1, ge=1, le=50)
    first_trip_only: bool = False
    featured: bool = False


class OpsPromotionOut(PromotionOut):
    id: str
    is_active: bool
    total_limit: int | None
    per_user_limit: int
    used: int


@ops_router.get("", response_model=list[OpsPromotionOut])
async def ops_list_promotions(
    _: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> list[OpsPromotionOut]:
    rows = (
        (
            await db.execute(
                select(Promotion)
                .where(Promotion.kind == "public")
                .order_by(Promotion.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        OpsPromotionOut(
            **_out(p).model_dump(),
            id=str(p.id),
            is_active=p.is_active,
            total_limit=p.total_limit,
            per_user_limit=p.per_user_limit,
            used=await service.used_count(db, p.id),
        )
        for p in rows
    ]


@ops_router.post("", response_model=OpsPromotionOut, status_code=201)
async def ops_create_promotion(
    payload: PromotionCreate,
    _: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    if bool(payload.percent_off) == bool(payload.amount_off):
        raise AppError("Chọn đúng một kiểu giảm: theo % hoặc số tiền cố định")
    code = service.normalize(payload.code)
    if await service.find(db, code) is not None:
        raise AppError("Mã đã tồn tại")
    p = Promotion(kind="public", **{**payload.model_dump(), "code": code})
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return OpsPromotionOut(
        **_out(p).model_dump(),
        id=str(p.id),
        is_active=True,
        total_limit=p.total_limit,
        per_user_limit=p.per_user_limit,
        used=0,
    )


@ops_router.post("/{code}/deactivate", response_model=OpsPromotionOut)
async def ops_deactivate_promotion(
    code: str,
    _: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    p = await service.find(db, code)
    if p is None:
        raise NotFoundError("Không tìm thấy mã")
    p.is_active = False
    await db.commit()
    return OpsPromotionOut(
        **_out(p).model_dump(),
        id=str(p.id),
        is_active=False,
        total_limit=p.total_limit,
        per_user_limit=p.per_user_limit,
        used=await service.used_count(db, p.id),
    )


class FeaturedIn(BaseModel):
    featured: bool


@ops_router.post("/{code}/featured", response_model=OpsPromotionOut)
async def ops_set_featured(
    code: str,
    payload: FeaturedIn,
    _: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    """Bật/tắt hiện mã ở mục "Voucher hôm nay" trên trang chủ app khách."""
    p = await service.find(db, code)
    if p is None or p.kind != "public":
        raise NotFoundError("Không tìm thấy mã")
    p.featured = payload.featured
    await db.commit()
    return OpsPromotionOut(
        **_out(p).model_dump(),
        id=str(p.id),
        is_active=p.is_active,
        total_limit=p.total_limit,
        per_user_limit=p.per_user_limit,
        used=await service.used_count(db, p.id),
    )


class CopyIn(BaseModel):
    code: str = Field(min_length=3, max_length=32)
    starts_at: datetime
    ends_at: datetime


@ops_router.post("/{code}/copy", response_model=OpsPromotionOut, status_code=201)
async def ops_copy_promotion(
    code: str,
    payload: CopyIn,
    _: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    """Nhân bản một mã sang ngày khác (giữ mức giảm, giới hạn, hiện trang chủ) — đặt voucher hằng ngày nhanh."""
    src = await service.find(db, code)
    if src is None or src.kind != "public":
        raise NotFoundError("Không tìm thấy mã")
    if payload.ends_at <= payload.starts_at:
        raise AppError("Giờ kết thúc phải sau giờ bắt đầu")
    new_code = service.normalize(payload.code)
    if await service.find(db, new_code) is not None:
        raise AppError("Mã đã tồn tại")
    p = Promotion(
        kind="public",
        code=new_code,
        title=src.title,
        description=src.description,
        percent_off=src.percent_off,
        amount_off=src.amount_off,
        max_discount=src.max_discount,
        min_fare=src.min_fare,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        total_limit=src.total_limit,
        per_user_limit=src.per_user_limit,
        first_trip_only=src.first_trip_only,
        featured=src.featured,
    )
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return OpsPromotionOut(
        **_out(p).model_dump(),
        id=str(p.id),
        is_active=True,
        total_limit=p.total_limit,
        per_user_limit=p.per_user_limit,
        used=0,
    )
