"""Console: mã QR đang đặt ở quán, gara. Tên và địa chỉ do tài xế gõ nhưng hiện trên trang mang tên
GoAn, nên nhân viên phải sửa được tên sai và ngừng được mã đặt bừa."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES, PartnerType
from app.core.exceptions import ConflictError, NotFoundError
from app.core.money import vnd
from app.core.pii import mask_phone
from app.database import get_db
from app.deps import require_permission
from app.domains.iam.models import StaffUser
from app.domains.notifications import service as notifications
from app.domains.partners import portal
from app.domains.partners.driver_points import point_url
from app.domains.partners.models import Partner, PartnerCommission
from app.domains.trips.models import Trip
from app.domains.users.models import User

router = APIRouter(prefix="/ops/qr-points", tags=["ops-partners"])


class OpsQrPointOut(BaseModel):
    id: uuid.UUID
    type: PartnerType
    name: str
    address: str | None
    lat: float | None
    lng: float | None
    active: bool
    has_portal: bool  # đã cấp link xem số liệu cho chủ quán
    scans: int
    trips: int  # chuyến đã chạy xong đặt qua mã này
    commission_rate: Decimal  # % cước; chỉ quán được hưởng
    commission_owed: Decimal  # đã ghi nhận, chưa chuyển cho quán
    print_url: str
    driver_id: uuid.UUID | None  # trống = đối tác do GoAn ký
    driver_name: str | None
    driver_phone: str | None  # đã che
    created_at: datetime


class OpsQrPointList(BaseModel):
    items: list[OpsQrPointOut]
    total: int  # số mã khớp bộ lọc, có thể nhiều hơn số dòng trả về


def _done():
    """Số chuyến xong của từng mã, tính ngay trong câu truy vấn để sắp xếp được."""
    return (
        select(func.count())
        .select_from(Trip)
        .where(Trip.restaurant_partner_id == Partner.id, Trip.status.in_(SETTLED_TRIP_STATUSES))
        .correlate(Partner)
        .scalar_subquery()
    )


def _owed():
    return (
        select(func.coalesce(func.sum(PartnerCommission.amount), 0))
        .where(PartnerCommission.partner_id == Partner.id, PartnerCommission.paid_at.is_(None))
        .correlate(Partner)
        .scalar_subquery()
    )


def _out(p: Partner, trips: int, owed: Decimal, driver: User | None) -> OpsQrPointOut:
    return OpsQrPointOut(
        id=p.id,
        type=p.type,
        name=p.name,
        address=p.address,
        lat=p.lat,
        lng=p.lng,
        active=p.active,
        has_portal=p.portal_key_hash is not None,
        scans=p.scan_count,
        trips=trips,
        commission_rate=p.commission_rate,
        commission_owed=vnd(owed),
        print_url=f"{point_url(p.qr_code_token or '')}/in",
        driver_id=p.created_by_driver_id,
        driver_name=driver.full_name if driver else None,
        driver_phone=mask_phone(driver.phone) if driver else None,
        created_at=p.created_at,
    )


@router.get("", response_model=OpsQrPointList)
async def list_qr_points(
    status: Literal["active", "stopped", "all"] = "active",
    q: str = Query(default="", max_length=80, description="Tên, địa chỉ hoặc tên tài xế"),
    sort: Literal["newest", "scans", "trips"] = "newest",
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: StaffUser = Depends(require_permission("partner:partner:read")),
    db: AsyncSession = Depends(get_db),
) -> OpsQrPointList:
    trips = _done()
    where: list[ColumnElement[bool]] = [Partner.qr_code_token.is_not(None)]
    if status != "all":
        where.append(Partner.active.is_(status == "active"))
    if q.strip():
        term = q.strip()
        where.append(
            or_(
                Partner.name.icontains(term, autoescape=True),
                Partner.address.icontains(term, autoescape=True),
                User.full_name.icontains(term, autoescape=True),
            )
        )
    order = {"newest": Partner.created_at, "scans": Partner.scan_count, "trips": trips}[sort]
    rows = await db.execute(
        select(Partner, trips, _owed(), User)
        .outerjoin(User, User.id == Partner.created_by_driver_id)
        .where(*where)
        .order_by(order.desc(), Partner.created_at.desc(), Partner.id)
        .limit(limit)
        .offset(offset)
    )
    total = await db.scalar(
        select(func.count())
        .select_from(Partner)
        .outerjoin(User, User.id == Partner.created_by_driver_id)
        .where(*where)
    )
    return OpsQrPointList(
        items=[_out(p, n, owed, u) for p, n, owed, u in rows.all()], total=total or 0
    )


class QrPointEdit(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    address: str = Field(min_length=3, max_length=255)
    active: bool
    commission_rate: Decimal | None = Field(default=None, ge=0, le=20)  # trống = giữ nguyên

    @field_validator("name", "address", mode="before")
    @classmethod
    def _trim(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


@router.put("/{point_id}", response_model=OpsQrPointOut)
async def edit_qr_point(
    point_id: uuid.UUID,
    payload: QrPointEdit,
    _: StaffUser = Depends(require_permission("partner:partner:write")),
    db: AsyncSession = Depends(get_db),
) -> OpsQrPointOut:
    """Sửa tên, địa chỉ, bật tắt mã. Nội dung mã QR không đổi nên tờ đã in vẫn dùng được."""
    p = await db.get(Partner, point_id)
    if p is None or p.qr_code_token is None:
        raise NotFoundError("Không tìm thấy mã QR này")
    driver = await db.get(User, p.created_by_driver_id) if p.created_by_driver_id else None
    if payload.active and not p.active and driver is not None:
        running = await db.scalar(
            select(func.count())
            .select_from(Partner)
            .where(Partner.created_by_driver_id == driver.id, Partner.active.is_(True))
        )
        if (running or 0) >= settings.DRIVER_QR_POINTS_MAX:
            raise ConflictError(
                f"Tài xế đã có đủ {settings.DRIVER_QR_POINTS_MAX} mã đang dùng, ngừng bớt một mã trước"
            )
    stopped = p.active and not payload.active
    p.name, p.address, p.active = payload.name, payload.address, payload.active
    if payload.commission_rate is not None:
        if payload.commission_rate > 0 and p.type is not PartnerType.RESTAURANT:
            raise ConflictError("Hoa hồng chỉ tính cho quán, gara và khách sạn không có")
        p.commission_rate = payload.commission_rate  # chỉ áp cho chuyến kết thúc từ giờ
    await db.commit()
    await db.refresh(p)
    trips, owed = (
        await db.execute(select(_done(), _owed()).select_from(Partner).where(Partner.id == p.id))
    ).one()
    out = _out(p, trips, owed, driver)
    if stopped and driver is not None:
        # Mã biến mất khỏi app tài xế: phải nói, không họ vẫn để tờ giấy hỏng ở quán.
        await notifications.send_push(
            db,
            driver.id,
            title="Mã QR đã ngừng dùng",
            body=f"GoAn đã ngừng mã ở {p.name}. Gỡ tờ đã dán, cần hỏi thêm hãy nhắn hỗ trợ.",
            data={"type": "qr_point"},
        )
    return out


class PortalLinkOut(BaseModel):
    url: str


@router.post("/{point_id}/portal", response_model=PortalLinkOut)
async def create_portal_link(
    point_id: uuid.UUID,
    _: StaffUser = Depends(require_permission("partner:partner:write")),
    db: AsyncSession = Depends(get_db),
) -> PortalLinkOut:
    """Cấp link xem số liệu cho chủ quán. Chỉ hiện một lần; cấp lại thì link cũ hết hiệu lực."""
    p = await db.get(Partner, point_id)
    if p is None or p.qr_code_token is None:
        raise NotFoundError("Không tìm thấy mã QR này")
    return PortalLinkOut(url=await portal.issue_link(db, p))


@router.delete("/{point_id}/portal", status_code=204)
async def revoke_portal_link(
    point_id: uuid.UUID,
    _: StaffUser = Depends(require_permission("partner:partner:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    p = await db.get(Partner, point_id)
    if p is None:
        raise NotFoundError("Không tìm thấy mã QR này")
    p.portal_key_hash = None
    await db.commit()
