import re
import secrets
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

import segno
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES, UserRole
from app.core.exceptions import AppError, NotFoundError
from app.core.money import vnd
from app.database import get_db
from app.deps import require_permission
from app.domains.company import service
from app.domains.company.models import CompanyEntry, CompanyLead, CompanyNotice, MarketingLink
from app.domains.company.schemas import PERIOD, Dong, Optional, Text
from app.domains.iam.models import StaffUser
from app.domains.partners.models import Partner
from app.domains.promotions import service as promotions
from app.domains.promotions.models import ReferralReward
from app.domains.trips.models import Trip
from app.domains.users.models import User

router = APIRouter(prefix="/ops/company/marketing", tags=["ops-company"])
public_router = APIRouter(prefix="/public/site", tags=["public"], include_in_schema=False)
page_router = APIRouter(tags=["public"], include_in_schema=False)

WRITE = "company:marketing:write"
Page = Literal[
    "/gioi-thieu",
    "/bang-gia",
    "/dich-vu/lai-ho",
    "/dich-vu/hen-gio",
    "/dich-vu/dat-ho",
    "/dich-vu/dua-xe-di-viec",
    "/an-toan",
    "/tai-xe",
    "/doi-tac",
]
ROBOTS = re.compile(
    r"(?<!cu)bot|crawl|spider|preview|facebookexternalhit|whatsapp|curl|wget|python", re.I
)


class LinkIn(BaseModel):
    name: Text = Field(min_length=3, max_length=120)
    channel: Literal["facebook", "zalo", "tiktok", "google", "print", "partner", "other"]
    page: Page = "/gioi-thieu"
    promo_code: Optional = Field(default=None, max_length=32)


class LinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    channel: str
    page: str
    promo_code: str | None
    visits: int
    created_at: datetime
    closed_at: datetime | None
    url: str = ""
    qr: str = Field(default="", description="Ảnh QR dạng data URI để in")


class NoticeIn(BaseModel):
    title: Text = Field(min_length=3, max_length=80)
    body: Optional = Field(default=None, max_length=200)
    page: Page | None = None
    on_web: bool = True
    on_app: bool = True
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def _shown(self) -> "NoticeIn":
        if self.ends_on < self.starts_on:
            raise ValueError("Ngày kết thúc phải sau ngày bắt đầu")
        if not (self.on_web or self.on_app):
            raise ValueError("Chọn ít nhất một chỗ để hiện")
        return self


class NoticeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    body: str | None
    page: str | None
    on_web: bool
    on_app: bool
    starts_on: date
    ends_on: date
    stopped_at: datetime | None


class PublicNotice(BaseModel):
    title: str
    body: str | None
    page: str | None


class VoucherResult(BaseModel):
    code: str
    trips: int
    fares: Dong
    discount: Dong
    commission: Dong


class PlaceResult(BaseModel):
    name: str
    trips: int
    scans: int = Field(description="Tổng lượt quét từ trước tới nay")


class MarketingReport(BaseModel):
    period: str
    new_accounts: int
    first_trips: int = Field(description="Khách đi chuyến đầu tiên trong tháng")
    returning: int = Field(description="Khách đã đi từ trước và đi lại trong tháng")
    referred: int
    site_leads: int
    spend: Dong = Field(description="Khoản chi loại Quảng cáo trong sổ thu chi")
    discount: Dong
    cost_per_customer: Dong | None = Field(
        description="(Quảng cáo + voucher) chia cho số khách đi chuyến đầu"
    )
    vouchers: list[VoucherResult]
    places: list[PlaceResult]


@router.get("/report", response_model=MarketingReport)
async def marketing_report(
    period: str = Query(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> MarketingReport:
    """Hiệu quả marketing một tháng, ghép từ app, website và sổ thu chi."""
    start, end = service.month_instants(period)
    first_day, after = service.month_days(period)
    settled = Trip.status.in_(SETTLED_TRIP_STATUSES)
    in_month = (settled, Trip.completed_at >= start, Trip.completed_at < end)

    async def count(model: type, *where: object) -> int:
        return await db.scalar(select(func.count()).select_from(model).where(*where)) or 0  # type: ignore[arg-type]

    debut = (
        select(Trip.rider_id, func.min(Trip.completed_at).label("at"))
        .where(settled)
        .group_by(Trip.rider_id)
        .subquery()
    )
    first_trips = (
        await db.scalar(
            select(func.count()).select_from(debut).where(debut.c.at >= start, debut.c.at < end)
        )
        or 0
    )
    riders = await db.scalar(select(func.count(func.distinct(Trip.rider_id))).where(*in_month)) or 0
    spend = vnd(
        await db.scalar(
            select(func.coalesce(func.sum(CompanyEntry.amount), 0)).where(
                CompanyEntry.category == "marketing",
                CompanyEntry.voided_at.is_(None),
                CompanyEntry.occurred_on >= first_day,
                CompanyEntry.occurred_on < after,
            )
        )
        or 0
    )
    discount = vnd(
        await db.scalar(select(func.coalesce(func.sum(Trip.discount_amount), 0)).where(*in_month))
        or 0
    )
    used = await db.execute(
        select(
            Trip.promo_code,
            func.count(),
            func.coalesce(func.sum(Trip.final_fare), 0),
            func.coalesce(func.sum(Trip.discount_amount), 0),
            func.coalesce(func.sum(Trip.platform_commission), 0),
        )
        .where(*in_month, Trip.promo_code.is_not(None))
        .group_by(Trip.promo_code)
        .order_by(func.count().desc())
        .limit(20)
    )
    places = await db.execute(
        select(Partner.name, func.count(Trip.id), Partner.scan_count)
        .join(Trip, Trip.restaurant_partner_id == Partner.id)
        .where(*in_month)
        .group_by(Partner.id)
        .order_by(func.count(Trip.id).desc())
        .limit(10)
    )
    return MarketingReport(
        period=period,
        new_accounts=await count(
            User, User.role == UserRole.RIDER, User.created_at >= start, User.created_at < end
        ),
        first_trips=first_trips,
        returning=riders - first_trips,
        referred=await count(
            ReferralReward, ReferralReward.created_at >= start, ReferralReward.created_at < end
        ),
        site_leads=await count(
            CompanyLead,
            CompanyLead.source == "site",
            CompanyLead.created_at >= start,
            CompanyLead.created_at < end,
        ),
        spend=spend,
        discount=discount,
        cost_per_customer=(spend + discount) / Decimal(first_trips) if first_trips else None,
        vouchers=[
            VoucherResult(code=c or "", trips=n, fares=f, discount=d, commission=k)
            for c, n, f, d, k in used.tuples()
        ],
        places=[PlaceResult(name=n, trips=t, scans=s) for n, t, s in places.tuples()],
    )


def _link_out(row: MarketingLink) -> LinkOut:
    out = LinkOut.model_validate(row)
    out.url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/t/l/{row.code}"
    out.qr = segno.make(out.url, error="m", micro=False).svg_data_uri(
        scale=6, border=2, dark="#10243A"
    )
    return out


@router.get("/links", response_model=list[LinkOut])
async def list_links(
    db: AsyncSession = Depends(get_db), _: StaffUser = Depends(require_permission(WRITE))
) -> list[LinkOut]:
    rows = await db.scalars(
        select(MarketingLink)
        .order_by(MarketingLink.closed_at.is_not(None), MarketingLink.created_at.desc())
        .limit(200)
    )
    return [_link_out(r) for r in rows]


@router.post("/links", response_model=LinkOut, status_code=201)
async def add_link(
    body: LinkIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(WRITE)),
) -> LinkOut:
    """Link riêng cho từng bài đăng, tờ rơi để biết chỗ nào có người xem."""
    data = body.model_dump()
    if body.promo_code:
        promo = await promotions.find(db, promotions.normalize(body.promo_code))
        if promo is None or promo.kind != "public":
            raise AppError("Không có voucher công khai nào mang mã này. Tạo ở mục Voucher trước")
        data["promo_code"] = promo.code
    row = MarketingLink(**data, code=secrets.token_hex(4), visits=0, created_by=staff.id)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _link_out(row)


@router.post("/links/{link_id}/close", response_model=LinkOut)
async def close_link(
    link_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> LinkOut:
    """Ngừng đếm. Người bấm vào vẫn về được trang chủ, tờ rơi đã in không thành link hỏng."""
    row = await db.get(MarketingLink, link_id)
    if row is None:
        raise NotFoundError("Không tìm thấy link này")
    row.closed_at = row.closed_at or datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _link_out(row)


@page_router.get("/t/l/{code}")
async def follow_link(
    code: str, request: Request, db: AsyncSession = Depends(get_db)
) -> RedirectResponse:
    row = await db.scalar(
        select(MarketingLink).where(
            MarketingLink.code == code.replace("\x00", "").lower(),
            MarketingLink.closed_at.is_(None),
        )
    )
    to = "/gioi-thieu"
    if row is not None:
        to = f"{row.page}?ma={quote(row.promo_code, safe='')}" if row.promo_code else row.page
        if not ROBOTS.search(request.headers.get("user-agent", "bot")):
            await db.execute(
                update(MarketingLink)
                .where(MarketingLink.id == row.id)
                .values(visits=MarketingLink.visits + 1)
                .execution_options(synchronize_session=False)
            )
            await db.commit()
    return RedirectResponse(
        to, status_code=302, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}
    )


@router.get("/notices", response_model=list[NoticeOut])
async def list_notices(
    db: AsyncSession = Depends(get_db), _: StaffUser = Depends(require_permission(WRITE))
) -> list[CompanyNotice]:
    rows = await db.scalars(
        select(CompanyNotice).order_by(CompanyNotice.created_at.desc()).limit(50)
    )
    return list(rows)


@router.post("/notices", response_model=NoticeOut, status_code=201)
async def add_notice(
    body: NoticeIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(WRITE)),
) -> CompanyNotice:
    """Đăng một dòng tin lên đầu website và trang chủ app khách. Tin mới nhất thay tin cũ."""
    if body.ends_on < service.today():
        raise AppError("Ngày kết thúc đã qua")
    row = CompanyNotice(**body.model_dump(), created_by=staff.id)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.post("/notices/{notice_id}/stop", response_model=NoticeOut)
async def stop_notice(
    notice_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> CompanyNotice:
    row = await db.get(CompanyNotice, notice_id)
    if row is None:
        raise NotFoundError("Không tìm thấy tin này")
    row.stopped_at = row.stopped_at or datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return row


@public_router.get("/notice", response_model=PublicNotice | None)
async def current_notice(
    place: Literal["web", "app"] = "web", db: AsyncSession = Depends(get_db)
) -> CompanyNotice | None:
    """Tin đang chạy cho website hoặc app khách; không có thì trả null."""
    now = service.today()
    return await db.scalar(
        select(CompanyNotice)
        .where(
            CompanyNotice.stopped_at.is_(None),
            CompanyNotice.starts_on <= now,
            CompanyNotice.ends_on >= now,
            (CompanyNotice.on_web if place == "web" else CompanyNotice.on_app).is_(True),
        )
        .order_by(CompanyNotice.created_at.desc())
        .limit(1)
    )
