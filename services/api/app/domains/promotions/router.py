from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import TimeBand
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.database import get_db
from app.deps import get_current_rider, get_current_staff, get_current_user, require_permission
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.pricing import tables as pricing_tables
from app.domains.promotions import service
from app.domains.promotions.models import Promotion
from app.domains.users.models import User

VoucherCode = Annotated[str, Path(max_length=32)]

router = APIRouter(prefix="/promotions", tags=["promotions"])
ops_router = APIRouter(prefix="/ops/promotions", tags=["ops-promotions"])
vouchers_router = APIRouter(prefix="/vouchers", tags=["vouchers"])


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
    level: int = 1
    purpose: str | None = None
    conditions_note: str | None = None
    a_price: Decimal | None = None
    b_price_per_km: Decimal | None = None
    min_distance_km: Decimal | None = None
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
        level=p.level or 1,
        purpose=p.purpose,
        conditions_note=p.conditions_note,
        a_price=p.a_price,
        b_price_per_km=p.b_price_per_km,
        min_distance_km=p.min_distance_km,
        remaining=remaining,
        usable=reason is None,
        reason=reason,
    )


class CheckRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    fare: Decimal = Field(ge=0)
    distance_km: Decimal | None = Field(default=None, ge=0, le=1000)
    time_band: TimeBand | None = None
    hourly: bool = Field(default=False, description="Thử mã cho chuyến thuê theo giờ")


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
    q = await service.quote(
        db,
        rider,
        payload.code,
        payload.fare,
        distance_km=payload.distance_km,
        time_band=payload.time_band,
        hourly=payload.hourly,
    )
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


class PromotionCreate(BaseModel):
    code: str = Field(min_length=3, max_length=32)
    title: str = Field(min_length=3, max_length=120)
    description: str | None = None
    percent_off: int | None = Field(default=None, ge=1, le=100)
    amount_off: Decimal | None = Field(default=None, gt=0)
    max_discount: Decimal | None = Field(default=None, gt=0)
    a_price: Decimal | None = Field(default=None, ge=0)
    b_price_per_km: Decimal | None = Field(default=None, ge=0)
    min_fare: Decimal = Decimal("0")
    min_distance_km: Decimal | None = Field(default=None, gt=0, le=1000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    total_limit: int | None = Field(default=None, ge=1)
    per_user_limit: int = Field(default=1, ge=1, le=50)
    first_trip_only: bool = False
    featured: bool = False
    level: int = Field(default=1, ge=1, le=5)
    purpose: str | None = Field(default=None, max_length=200)
    conditions_note: str | None = Field(default=None, max_length=500)


class OpsPromotionOut(PromotionOut):
    id: str
    is_active: bool
    total_limit: int | None
    per_user_limit: int
    used: int
    approval_status: str
    created_at: datetime | None = None
    created_by: str | None = None
    approved_by: str | None = None
    approved_at: datetime | None = None
    review_note: str | None = None
    seen: str = Field(description="Dấu của nội dung voucher, gửi lại khi duyệt")


async def _ops_out(db: AsyncSession, p: Promotion) -> OpsPromotionOut:
    emails = {}
    for sid in {p.created_by_staff_id, p.approved_by_staff_id} - {None}:
        staff = await db.get(StaffUser, sid)
        emails[sid] = staff.email if staff else None
    return OpsPromotionOut(
        **_out(p).model_dump(),
        id=str(p.id),
        is_active=p.is_active,
        total_limit=p.total_limit,
        per_user_limit=p.per_user_limit,
        used=await service.used_count(db, p.id),
        approval_status=p.approval_status,
        created_at=p.created_at,
        created_by=emails.get(p.created_by_staff_id),
        approved_by=emails.get(p.approved_by_staff_id),
        approved_at=p.approved_at,
        review_note=p.review_note,
        seen=service.seal(p),
    )


async def _ops_viewer(staff: StaffUser = Depends(get_current_staff)) -> StaffUser:
    if not (
        iam_service.has_permission(staff, "pricing:promo:write")
        or iam_service.has_permission(staff, "pricing:rule:write")
    ):
        raise PermissionDeniedError(
            "Thiếu quyền 'pricing:promo:write'",
            details={"required_permission": "pricing:promo:write", "email": staff.email},
        )
    return staff


def _check_kind(payload: PromotionCreate) -> None:
    kinds = [
        bool(payload.percent_off),
        bool(payload.amount_off),
        payload.a_price is not None or payload.b_price_per_km is not None,
    ]
    if sum(kinds) != 1:
        raise AppError(
            "Chọn đúng một kiểu voucher: giảm theo %, giảm số tiền, hoặc giá km đầu / km sau"
        )
    if payload.starts_at and payload.ends_at and payload.ends_at <= payload.starts_at:
        raise AppError("Thời gian kết thúc phải sau thời gian bắt đầu")


@ops_router.get("", response_model=list[OpsPromotionOut])
async def ops_list_promotions(
    _: StaffUser = Depends(_ops_viewer),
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
    return [await _ops_out(db, p) for p in rows]


@ops_router.post("", response_model=OpsPromotionOut, status_code=201)
async def ops_create_promotion(
    payload: PromotionCreate,
    staff: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    """Marketing tạo voucher ở trạng thái chờ duyệt — chưa ai dùng được cho tới khi người sửa
    giá duyệt."""
    _check_kind(payload)
    code = service.normalize(payload.code)
    if await service.find(db, code) is not None:
        raise AppError("Mã đã tồn tại")
    p = Promotion(
        kind="public",
        **{**payload.model_dump(), "code": code},
        approval_status="pending",
        created_by_staff_id=staff.id,
    )
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return await _ops_out(db, p)


@ops_router.put("/{code}", response_model=OpsPromotionOut)
async def ops_update_promotion(
    code: VoucherCode,
    payload: PromotionCreate,
    staff: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    """Sửa voucher. Voucher đã duyệt mà sửa thì quay về chờ duyệt lại — không để nội dung đã
    duyệt bị đổi lặng lẽ."""
    _check_kind(payload)
    p = await service.find(db, code)
    if p is None or p.kind != "public":
        raise NotFoundError("Không tìm thấy mã")
    await db.refresh(p, with_for_update=True)
    if await service.used_count(db, p.id) > 0:
        raise ConflictError("Voucher đã có người dùng — tắt mã này và tạo mã mới")
    data = payload.model_dump(exclude={"code"})
    for k, v in data.items():
        setattr(p, k, v)
    p.approval_status = "pending"
    p.approved_by_staff_id = None
    p.approved_at = None
    p.created_by_staff_id = p.created_by_staff_id or staff.id
    await db.commit()
    await db.refresh(p)
    return await _ops_out(db, p)


@ops_router.delete("/{code}", status_code=204)
async def ops_delete_promotion(
    code: VoucherCode,
    _: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Xoá hẳn chỉ áp cho voucher chưa ai dùng; đã có người dùng thì chỉ được tắt."""
    p = await service.find(db, code)
    if p is None or p.kind != "public":
        raise NotFoundError("Không tìm thấy mã")
    if await service.used_count(db, p.id) > 0 or p.approval_status == "approved" and p.is_active:
        raise ConflictError("Chỉ xoá được voucher chưa chạy và chưa ai dùng — hãy tắt mã")
    await db.delete(p)
    await db.commit()


class ReviewIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class ApproveIn(ReviewIn):
    seen: str = Field(max_length=64, description="`seen` của bản người duyệt đang xem")


async def _review(db: AsyncSession, staff: StaffUser, code: str) -> Promotion:
    await pricing_tables.assert_editor(db, staff)
    p = await service.find(db, code)
    if p is None or p.kind != "public":
        raise NotFoundError("Không tìm thấy mã")
    await db.refresh(p, with_for_update=True)
    if p.approval_status != "pending":
        raise ConflictError("Voucher không ở trạng thái chờ duyệt")
    if p.created_by_staff_id == staff.id:
        raise PermissionDeniedError("Không được tự duyệt voucher do chính mình tạo")
    return p


@ops_router.post("/{code}/approve", response_model=OpsPromotionOut)
async def ops_approve_promotion(
    code: VoucherCode,
    payload: ApproveIn,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    """Người sửa giá duyệt voucher của Marketing → voucher chạy cùng Giá 1."""
    p = await _review(db, staff, code)
    if service.seal(p) != payload.seen:
        raise ConflictError("Voucher vừa được sửa. Xem lại nội dung mới rồi duyệt")
    p.approval_status = "approved"
    p.approved_by_staff_id = staff.id
    p.approved_at = datetime.now(timezone.utc)
    p.review_note = payload.note
    await db.commit()
    await db.refresh(p)
    return await _ops_out(db, p)


@ops_router.post("/{code}/reject", response_model=OpsPromotionOut)
async def ops_reject_promotion(
    code: VoucherCode,
    payload: ReviewIn,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    if not (payload.note or "").strip():
        raise AppError("Ghi lý do từ chối để Marketing sửa lại")
    p = await _review(db, staff, code)
    p.approval_status = "rejected"
    p.approved_by_staff_id = staff.id
    p.review_note = payload.note
    await db.commit()
    await db.refresh(p)
    return await _ops_out(db, p)


@ops_router.post("/{code}/deactivate", response_model=OpsPromotionOut)
async def ops_deactivate_promotion(
    code: VoucherCode,
    _: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    p = await service.find(db, code)
    if p is None or p.kind == service.PARTY:
        raise NotFoundError("Không tìm thấy mã")
    p.is_active = False
    await db.commit()
    return await _ops_out(db, p)


class FeaturedIn(BaseModel):
    featured: bool


@ops_router.post("/{code}/featured", response_model=OpsPromotionOut)
async def ops_set_featured(
    code: VoucherCode,
    payload: FeaturedIn,
    _: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    """Bật/tắt hiện mã ở mục "Ưu đãi" trên trang chủ app khách (chỉ hiện khi đã duyệt)."""
    p = await service.find(db, code)
    if p is None or p.kind != "public":
        raise NotFoundError("Không tìm thấy mã")
    p.featured = payload.featured
    await db.commit()
    return await _ops_out(db, p)


class CopyIn(BaseModel):
    code: str = Field(min_length=3, max_length=32)
    starts_at: datetime
    ends_at: datetime


@ops_router.post("/{code}/copy", response_model=OpsPromotionOut, status_code=201)
async def ops_copy_promotion(
    code: VoucherCode,
    payload: CopyIn,
    staff: StaffUser = Depends(require_permission("pricing:promo:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsPromotionOut:
    """Nhân bản một mã sang ngày khác (giữ mức giảm, giới hạn, hiện trang chủ). Mã mới vẫn phải
    được duyệt như mọi voucher khác."""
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
        a_price=src.a_price,
        b_price_per_km=src.b_price_per_km,
        min_fare=src.min_fare,
        min_distance_km=src.min_distance_km,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        total_limit=src.total_limit,
        per_user_limit=src.per_user_limit,
        first_trip_only=src.first_trip_only,
        featured=src.featured,
        level=src.level,
        purpose=src.purpose,
        conditions_note=src.conditions_note,
        approval_status="pending",
        created_by_staff_id=staff.id,
    )
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return await _ops_out(db, p)


class VoucherLookupOut(BaseModel):
    promotion: PromotionOut
    status: str
    personal: bool
    owned: bool | None
    usable: bool
    reason: str | None
    transferable: bool


class TransferIn(BaseModel):
    phone: str = Field(min_length=9, max_length=15)


def _lookup_out(r: service.Lookup) -> VoucherLookupOut:
    return VoucherLookupOut(
        promotion=_out(r.promotion, r.reason),
        status=r.status,
        personal=r.personal,
        owned=r.owned,
        usable=r.usable,
        reason=r.reason,
        transferable=r.transferable,
    )


@vouchers_router.get("/lookup/{code}", response_model=VoucherLookupOut)
async def lookup_voucher(code: VoucherCode, db: AsyncSession = Depends(get_db)) -> VoucherLookupOut:
    """Người chưa đăng nhập tra mã: còn hiệu lực không, là mã chung hay voucher cá nhân."""
    return _lookup_out(await service.lookup(db, code, None))


@vouchers_router.get("", response_model=list[PromotionOut])
async def my_vouchers(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[PromotionOut]:
    """Voucher cá nhân đang sở hữu (khách hoặc tài xế)."""
    return [_out(p) for p in await service.my_vouchers(db, user)]


@vouchers_router.get("/{code}", response_model=VoucherLookupOut)
async def check_voucher(
    code: VoucherCode, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> VoucherLookupOut:
    """Tra mã khi đã đăng nhập: mình có sở hữu không, dùng được không, chuyển được không."""
    return _lookup_out(await service.lookup(db, code, user))


@vouchers_router.post("/{code}/transfer", response_model=PromotionOut)
async def transfer_voucher(
    code: VoucherCode,
    payload: TransferIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PromotionOut:
    p = await service.transfer(db, user, code, payload.phone)
    await db.commit()
    return _out(p)
