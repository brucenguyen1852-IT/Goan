import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import DateTime, and_, delete, exists, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, NotFoundError
from app.core.timeutil import ensure_utc
from app.database import get_db
from app.deps import get_current_rider
from app.domains.company import ledger, service
from app.domains.company.marketing import campaigns
from app.domains.company.marketing.base import now, public_voucher
from app.domains.company.marketing.links import running
from app.domains.company.models import (
    CompanyNotice,
    MarketingCampaign,
    MarketingInbox,
    MarketingSend,
    NoticeRead,
)
from app.domains.users.models import User

inbox_router = APIRouter(prefix="/inbox", tags=["inbox"])

PURGE_LOCK = 5_305_301
NOTICE_SCREENS: dict[str | None, campaigns.Screen] = {
    "/dich-vu/lai-ho": "search",
    "/dich-vu/hen-gio": "search",
    "/dich-vu/dat-ho": "search",
    "/dich-vu/dua-xe-di-viec": "errand",
}


class InboxItem(BaseModel):
    id: uuid.UUID
    kind: Literal["offer", "notice"] = Field(description="notice là tin công ty đang chạy")
    title: str
    body: str | None
    photo_url: str | None = None
    promo_code: str | None = None
    code_over: bool = Field(default=False, description="Mã không còn dùng được, chỉ có khi mở tin")
    screen: campaigns.Screen | None = Field(description="Màn mà nút trong tin mở ra")
    at: datetime
    unread: bool


class InboxPage(BaseModel):
    items: list[InboxItem]
    before: datetime | None = Field(description="Gửi lại để lấy trang sau, trống là hết")


class UnreadOut(BaseModel):
    unread: int


def _offer(row: MarketingCampaign, at: datetime, unread: bool) -> InboxItem:
    base = settings.PUBLIC_BASE_URL.rstrip("/")
    return InboxItem(
        id=row.id,
        kind="offer",
        title=row.title,
        body=campaigns.words(row),
        photo_url=f"{base}/api/v1/public/site/marketing-photo/{row.photo}" if row.photo else None,
        promo_code=row.promo_code,
        screen=campaigns.screen_of(row),
        at=ensure_utc(at),
        unread=unread,
    )


def _notice(row: CompanyNotice, unread: bool) -> InboxItem:
    return InboxItem(
        id=row.id,
        kind="notice",
        title=row.title,
        body=row.body,
        screen=NOTICE_SCREENS.get(row.page),
        at=ensure_utc(row.created_at),
        unread=unread,
    )


def _oldest() -> datetime:
    return now() - timedelta(days=settings.INBOX_DAYS)


@inbox_router.get("", response_model=InboxPage)
async def my_inbox(
    before: AwareDatetime | None = Query(default=None, description="Lấy tin cũ hơn mốc này"),
    limit: int = Query(default=20, ge=1, le=50),
    user: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> InboxPage:
    """Hộp thông báo của khách, mới nhất trước. Trang đầu có thêm tin công ty đang chạy."""
    try:
        edge = before and ensure_utc(before)
    except OverflowError as exc:
        raise AppError("Mốc thời gian không hợp lệ") from exc
    items: list[InboxItem] = []
    if edge is None:
        notices = await db.execute(
            select(CompanyNotice, NoticeRead.opened_at)
            .outerjoin(
                NoticeRead,
                and_(NoticeRead.notice_id == CompanyNotice.id, NoticeRead.user_id == user.id),
            )
            .where(*running("app"))
            .order_by(CompanyNotice.created_at.desc())
        )
        items = [_notice(row, opened is None) for row, opened in notices.tuples()]
    mine = [MarketingInbox.user_id == user.id, MarketingInbox.created_at > _oldest()]
    if edge is not None:
        mine.append(MarketingInbox.created_at < edge)
    rows = (
        await db.execute(
            select(MarketingCampaign, MarketingInbox.created_at, MarketingInbox.opened_at)
            .join(MarketingInbox, MarketingInbox.campaign_id == MarketingCampaign.id)
            .where(*mine, MarketingCampaign.state != "stopped")
            .order_by(MarketingInbox.created_at.desc())
            .limit(limit + 1)
        )
    ).all()
    items += [_offer(row, at, opened is None) for row, at, opened in rows[:limit]]
    return InboxPage(items=items, before=items[-1].at if len(rows) > limit else None)


@inbox_router.get("/unread", response_model=UnreadOut)
async def inbox_unread(
    user: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> UnreadOut:
    """Số tin tới sau lần cuối khách mở hộp thông báo."""
    offers = (
        select(func.count())
        .select_from(MarketingInbox)
        .join(MarketingCampaign, MarketingCampaign.id == MarketingInbox.campaign_id)
        .where(
            MarketingInbox.user_id == user.id,
            MarketingInbox.created_at > _oldest(),
            MarketingInbox.seen_at.is_(None),
            MarketingCampaign.state != "stopped",
        )
        .scalar_subquery()
    )
    notices = (
        select(func.count())
        .select_from(CompanyNotice)
        .where(
            *running("app"),
            ~exists().where(
                NoticeRead.user_id == user.id, NoticeRead.notice_id == CompanyNotice.id
            ),
        )
        .scalar_subquery()
    )
    return UnreadOut(unread=await db.scalar(select(offers + notices)) or 0)


async def _read_notices(
    db: AsyncSession, user_id: uuid.UUID, *, opened: uuid.UUID | None = None
) -> None:
    at = literal(now(), DateTime(timezone=True))
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    fields = ["user_id", "notice_id", "seen_at"] + (["opened_at"] if opened else [])
    rows = select(
        literal(user_id, NoticeRead.user_id.type), CompanyNotice.id, *[at] * (len(fields) - 2)
    ).where(*running("app"), *([CompanyNotice.id == opened] if opened else []))
    added = insert(NoticeRead).from_select(fields, rows)
    await db.execute(
        added.on_conflict_do_update(
            index_elements=["user_id", "notice_id"],
            set_={"opened_at": func.coalesce(NoticeRead.opened_at, added.excluded.opened_at)},
        )
        if opened
        else added.on_conflict_do_nothing()
    )


@inbox_router.post("/seen", status_code=status.HTTP_204_NO_CONTENT)
async def inbox_seen(
    user: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> None:
    """Khách vừa mở hộp thông báo: xoá con số trên chuông."""
    await db.execute(
        update(MarketingInbox)
        .where(MarketingInbox.user_id == user.id, MarketingInbox.seen_at.is_(None))
        .values(seen_at=now())
    )
    await _read_notices(db, user.id)
    await db.commit()


@inbox_router.post("/{item_id}/open", response_model=InboxItem)
async def open_inbox_item(
    item_id: uuid.UUID,
    user: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> InboxItem:
    """Mở một tin và ghi nhận khách đã mở. Tin của người khác, tin đã gỡ thì không thấy."""
    found = (
        await db.execute(
            select(MarketingCampaign, MarketingInbox)
            .join(MarketingInbox, MarketingInbox.campaign_id == MarketingCampaign.id)
            .where(
                MarketingInbox.campaign_id == item_id,
                MarketingInbox.user_id == user.id,
                MarketingInbox.created_at > _oldest(),
                MarketingCampaign.state != "stopped",
            )
        )
    ).one_or_none()
    if found is not None:
        row, mine = found
        mine.seen_at = mine.seen_at or now()
        mine.opened_at = mine.opened_at or now()
        item = _offer(row, mine.created_at, False)
        await db.commit()
        try:
            await public_voucher(db, item.promo_code, live=True)
        except AppError:
            item.code_over = True
        return item
    notice = await db.scalar(
        select(CompanyNotice).where(CompanyNotice.id == item_id, *running("app"))
    )
    if notice is None:
        raise NotFoundError("Tin này không còn nữa")
    item = _notice(notice, False)
    await _read_notices(db, user.id, opened=item_id)
    await db.commit()
    return item


async def purge(db: AsyncSession) -> int:
    await ledger.one_at_a_time(db, PURGE_LOCK)
    old = MarketingInbox.created_at <= _oldest()
    await db.execute(
        update(MarketingSend)
        .where(
            MarketingSend.campaign_id == MarketingInbox.campaign_id,
            MarketingSend.user_id == MarketingInbox.user_id,
            MarketingSend.opened_at.is_(None),
            MarketingInbox.opened_at.is_not(None),
            old,
        )
        .values(opened_at=MarketingInbox.opened_at)
        .execution_options(synchronize_session=False)
    )
    for campaign_id, (total, opened, riders) in (await campaigns.inbox_tally(db, old)).items():
        await db.execute(
            update(MarketingCampaign)
            .where(MarketingCampaign.id == campaign_id)
            .values(
                inbox_past=MarketingCampaign.inbox_past + total,
                opened_past=MarketingCampaign.opened_past + opened,
                riders_past=MarketingCampaign.riders_past + riders,
            )
            .execution_options(synchronize_session=False)
        )
    gone = await db.execute(delete(MarketingInbox).where(old))
    over = select(CompanyNotice.id).where(
        or_(
            CompanyNotice.ends_on < service.today() - timedelta(days=settings.INBOX_DAYS),
            CompanyNotice.stopped_at <= _oldest(),
        )
    )
    await db.execute(delete(NoticeRead).where(NoticeRead.notice_id.in_(over)))
    await db.commit()
    return int(getattr(gone, "rowcount", 0))
