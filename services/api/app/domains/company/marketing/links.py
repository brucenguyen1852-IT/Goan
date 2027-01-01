import secrets
import uuid
from datetime import date, datetime, timezone
from typing import Literal
from urllib.parse import quote

import segno
from fastapi import Depends, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, NotFoundError
from app.database import get_db
from app.deps import require_permission
from app.domains.company import service
from app.domains.company.marketing.base import (
    ROBOTS,
    WRITE,
    Channel,
    Page,
    link_url,
    page_router,
    public_router,
    public_voucher,
    router,
)
from app.domains.company.models import CompanyNotice, MarketingHit, MarketingLink, MarketingPost
from app.domains.company.schemas import Optional, Text
from app.domains.iam.models import StaffUser


class LinkIn(BaseModel):
    name: Text = Field(min_length=3, max_length=120)
    channel: Channel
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
    downloads: int = Field(default=0, description="Lượt bấm tải app sau khi mở link này")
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


async def count(db: AsyncSession, code: str, *, visits: int = 0, downloads: int = 0) -> None:
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    row = insert(MarketingHit).values(
        day=service.today(), code=code, visits=visits, downloads=downloads
    )
    await db.execute(
        row.on_conflict_do_update(
            index_elements=["day", "code"],
            set_={
                "visits": MarketingHit.visits + visits,
                "downloads": MarketingHit.downloads + downloads,
            },
        )
    )


def _link_out(row: MarketingLink, downloads: int = 0) -> LinkOut:
    out = LinkOut.model_validate(row)
    out.downloads = downloads
    out.url = link_url(row.code)
    out.qr = segno.make(out.url, error="m", micro=False).svg_data_uri(
        scale=6, border=2, dark="#10243A"
    )
    return out


@router.get("/links", response_model=list[LinkOut])
async def list_links(
    db: AsyncSession = Depends(get_db), _: StaffUser = Depends(require_permission(WRITE))
) -> list[LinkOut]:
    taps = (
        select(func.coalesce(func.sum(MarketingHit.downloads), 0))
        .where(MarketingHit.code == MarketingLink.code)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(MarketingLink, taps)
        .where(MarketingLink.id.not_in(select(MarketingPost.link_id)))
        .order_by(MarketingLink.closed_at.is_not(None), MarketingLink.created_at.desc())
        .limit(200)
    )
    return [_link_out(row, n) for row, n in rows.tuples()]


@router.post("/links", response_model=LinkOut, status_code=201)
async def add_link(
    body: LinkIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(WRITE)),
) -> LinkOut:
    """Link riêng cho từng bài đăng, tờ rơi để biết chỗ nào có người xem."""
    data = body.model_dump() | {"promo_code": await public_voucher(db, body.promo_code)}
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


def robot(request: Request) -> bool:
    return bool(ROBOTS.search(request.headers.get("user-agent", "bot")))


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
        voucher = f"&ma={quote(row.promo_code, safe='')}" if row.promo_code else ""
        to = f"{row.page}?l={row.code}{voucher}"
        if not robot(request):
            await count(db, row.code, visits=1)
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


@page_router.get("/t/a/{app}")
async def download_app(
    app: Literal["rider", "driver"],
    request: Request,
    code: str = Query(default="", alias="l", max_length=12),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    to = settings.APP_RIDER_ANDROID_URL if app == "rider" else settings.APP_DRIVER_ANDROID_URL
    if not robot(request):
        known = (
            await db.scalar(
                select(MarketingLink.code).where(
                    MarketingLink.code == code.replace("\x00", "").lower()
                )
            )
            if code
            else None
        )
        await count(db, known or "", downloads=1)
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
    """Đăng tin lên đầu website (tin mới thay tin cũ) và hộp thông báo của app khách."""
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


def running(place: Literal["web", "app"]) -> list[ColumnElement[bool]]:
    today = service.today()
    return [
        CompanyNotice.stopped_at.is_(None),
        CompanyNotice.starts_on <= today,
        CompanyNotice.ends_on >= today,
        (CompanyNotice.on_web if place == "web" else CompanyNotice.on_app).is_(True),
    ]


@public_router.get("/notice", response_model=PublicNotice | None)
async def current_notice(
    place: Literal["web", "app"] = "web", db: AsyncSession = Depends(get_db)
) -> CompanyNotice | None:
    """Tin đang chạy cho website hoặc app khách; không có thì trả null."""
    return await db.scalar(
        select(CompanyNotice)
        .where(*running(place))
        .order_by(CompanyNotice.created_at.desc())
        .limit(1)
    )
