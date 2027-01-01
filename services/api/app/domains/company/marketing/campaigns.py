import time
import uuid
from datetime import datetime, timedelta
from typing import Literal, cast

from fastapi import Depends, Query, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import (
    ColumnElement,
    DateTime,
    Uuid,
    and_,
    case,
    exists,
    false,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES, UserRole, UserStatus
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.timeutil import ensure_utc
from app.database import get_db
from app.deps import require_permission
from app.domains.auth import email_login
from app.domains.company import service
from app.domains.company.marketing import posts, templates
from app.domains.company.marketing.base import (
    SEND,
    VIETNAM,
    WRITE,
    now,
    public_voucher,
    router,
)
from app.domains.company.models import MarketingCampaign, MarketingInbox, MarketingSend
from app.domains.company.schemas import Line, Optional, Text
from app.domains.iam.models import StaffUser
from app.domains.notifications import service as notifications
from app.domains.notifications.models import PushToken
from app.domains.trips.models import Trip
from app.domains.users import erasure
from app.domains.users.customers import SLEEP_DAYS, done_trips
from app.domains.users.models import User
from app.integrations import email as mailer
from app.redis_client import get_redis

Audience = Literal["all", "never", "sleeping", "frequent", "inspection", "debut"]
State = Literal["draft", "pending", "approved", "rejected", "done", "stopped"]
Screen = Literal["search", "promotions", "errand", "referral", "membership", "hourly", "party"]
AUTO = ("never", "sleeping", "debut")
EDITABLE = ("draft", "pending", "rejected")
FREQUENT_TRIPS = 5
INSPECTION_DAYS = 30
RESULT_DAYS = 7
BUSY_SECONDS = 20
LOCK = "marketing:sending"
REST = "marketing:mail-rest"
PUSH_REST = "marketing:push-rest"
PUSH_MISSES = "marketing:push-misses"
PUSH_PATIENCE = 3
REST_SECONDS = 1800
SCREENS: dict[str, "Screen"] = {"debut": "referral", "inspection": "errand"}


class CampaignIn(BaseModel):
    name: Line = Field(min_length=3, max_length=120, description="Tên nội bộ, khách không thấy")
    audience: Audience
    auto: bool = Field(default=False, description="true: tự gửi mỗi khi có khách vào nhóm")
    title: Line = Field(min_length=3, max_length=60)
    body: Text = Field(
        min_length=10, max_length=300, description="Ô {ma} được thay bằng mã voucher lúc gửi"
    )
    promo_code: Optional = Field(default=None, max_length=32)
    send_at: AwareDatetime | None = Field(default=None, description="Trống là gửi ngay khi duyệt")
    photo: str | None = Field(default=None, pattern=posts.PHOTO_NAME)
    screen: Screen | None = Field(
        default=None, description="Nút trong tin mở màn nào. Trống thì theo voucher và nhóm khách"
    )
    inbox_only: bool = Field(
        default=False, description="true: chỉ vào hộp thông báo, không gửi thông báo và email"
    )


class ApproveIn(BaseModel):
    seen: datetime = Field(description="updated_at của bản người duyệt đang xem")


class RejectIn(BaseModel):
    reason: Text = Field(min_length=5, max_length=300)


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    audience: Audience
    auto: bool
    title: str
    body: str
    promo_code: str | None
    send_at: datetime | None
    state: State
    review_note: str | None
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime
    photo: str | None
    screen: Screen | None
    inbox_only: bool
    inbox: int = Field(default=0, description="Đã vào hộp thông báo trong app")
    push: int = Field(default=0, description="Tới máy bằng thông báo")
    email: int = Field(default=0, description="Đã gửi qua email")
    missed: int = Field(default=0, description="Không gửi tới được")
    opened: int = Field(default=0, description="Người đã mở, ở hộp thông báo hay thư đều tính")
    riders: int = Field(
        default=0, description="Người nhận đi chuyến trong 7 ngày; không chứng minh là nhờ tin"
    )


class AudienceOut(BaseModel):
    total: int = Field(description="Khách thuộc nhóm, đều nhận trong hộp thông báo")
    agreed: int = Field(description="Đã đồng ý và đang liên lạc được")
    push: int
    email: int = Field(description="Chỉ tới được bằng email")


class CampaignTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    name: str
    audience: Audience
    auto: bool
    title: str
    body: str


def _group(audience: str, auto: bool) -> list[ColumnElement[bool]]:
    at = now()

    def ago(days: int) -> datetime:
        return at - timedelta(days=days)

    base: list[ColumnElement[bool]] = [
        User.role == UserRole.RIDER,
        User.status == UserStatus.ACTIVE,
        User.phone.not_like(f"{erasure.ERASED_PHONE}%"),
    ]
    trips, last = done_trips.c.trips, done_trips.c.last
    groups: dict[str, list[ColumnElement[bool]]] = {
        "all": [],
        "never": [trips.is_(None)],
        "sleeping": [last < ago(SLEEP_DAYS)],
        "frequent": [trips >= FREQUENT_TRIPS, last >= ago(SLEEP_DAYS)],
        "inspection": [
            User.inspection_due.between(
                service.today(), service.today() + timedelta(days=INSPECTION_DAYS)
            )
        ],
        "debut": [trips == 1, last.between(ago(3), at - timedelta(hours=2))],
    }
    if auto and audience == "never":
        base.append(User.created_at.between(ago(14), ago(3)))
    if auto and audience == "sleeping":
        base.append(last >= ago(2 * SLEEP_DAYS))
    return base + groups[audience]


_by_push = and_(
    User.offers_push.is_(True),
    exists().where(PushToken.user_id == User.id, PushToken.is_active.is_(True)),
)
_by_email = and_(User.offers_email.is_(True), User.login_email.is_not(None))


def _waiting(row: MarketingCampaign) -> list[ColumnElement[bool]]:
    return [
        *_group(row.audience, row.auto),
        exists().where(MarketingInbox.campaign_id == row.id, MarketingInbox.user_id == User.id),
        ~exists().where(MarketingSend.campaign_id == row.id, MarketingSend.user_id == User.id),
    ]


async def inbox_tally(
    db: AsyncSession, *where: ColumnElement[bool]
) -> dict[uuid.UUID, tuple[int, int, int]]:
    after_inbox, after_send = (
        exists().where(
            Trip.rider_id == MarketingInbox.user_id,
            Trip.status.in_(SETTLED_TRIP_STATUSES),
            Trip.requested_at >= since,
            Trip.requested_at < since + timedelta(days=RESULT_DAYS),
        )
        for since in (MarketingInbox.created_at, MarketingSend.sent_at)
    )
    rows = await db.execute(
        select(
            MarketingInbox.campaign_id,
            func.count(),
            *(
                func.sum(case((and_(*when), 1), else_=0))
                for when in (
                    (MarketingInbox.opened_at.is_not(None), MarketingSend.opened_at.is_(None)),
                    (after_inbox, or_(MarketingSend.via.is_(None), ~after_send)),
                )
            ),
        )
        .outerjoin(
            MarketingSend,
            and_(
                MarketingSend.campaign_id == MarketingInbox.campaign_id,
                MarketingSend.user_id == MarketingInbox.user_id,
            ),
        )
        .where(*where)
        .group_by(MarketingInbox.campaign_id)
    )
    return {key: (total, opened, riders) for key, total, opened, riders in rows.tuples()}


async def _outs(db: AsyncSession, rows: list[MarketingCampaign]) -> list[CampaignOut]:
    ids = [r.id for r in rows]
    sent = {
        key: counts
        for key, *counts in (
            await db.execute(
                select(
                    MarketingSend.campaign_id,
                    *(
                        func.sum(case((MarketingSend.via == via, 1), else_=0))
                        for via in ("push", "email")
                    ),
                    func.sum(case((MarketingSend.via.is_(None), 1), else_=0)),
                    func.count(MarketingSend.opened_at),
                )
                .where(MarketingSend.campaign_id.in_(ids))
                .group_by(MarketingSend.campaign_id)
            )
        ).tuples()
    }
    rode = dict(
        (
            await db.execute(
                select(MarketingSend.campaign_id, func.count(func.distinct(MarketingSend.user_id)))
                .join(Trip, Trip.rider_id == MarketingSend.user_id)
                .where(
                    MarketingSend.campaign_id.in_(ids),
                    MarketingSend.via.is_not(None),
                    Trip.status.in_(SETTLED_TRIP_STATUSES),
                    Trip.requested_at >= MarketingSend.sent_at,
                    Trip.requested_at < MarketingSend.sent_at + timedelta(days=RESULT_DAYS),
                )
                .group_by(MarketingSend.campaign_id)
            )
        )
        .tuples()
        .all()
    )
    kept = await inbox_tally(db, MarketingInbox.campaign_id.in_(ids))
    out = []
    for row in rows:
        item = CampaignOut.model_validate(row)
        item.push, item.email, item.missed, item.opened = sent.get(row.id, (0, 0, 0, 0))
        inbox, opened, riders = kept.get(row.id, (0, 0, 0))
        item.inbox = row.inbox_past + inbox
        item.opened += row.opened_past + opened
        item.riders = rode.get(row.id, 0) + row.riders_past + riders
        out.append(item)
    return out


async def _one(db: AsyncSession, row: MarketingCampaign) -> CampaignOut:
    await db.commit()
    await db.refresh(row)
    return (await _outs(db, [row]))[0]


async def _locked(db: AsyncSession, campaign_id: uuid.UUID) -> MarketingCampaign:
    row = await db.scalar(
        select(MarketingCampaign).where(MarketingCampaign.id == campaign_id).with_for_update()
    )
    if row is None:
        raise NotFoundError("Không tìm thấy tin này")
    return row


async def _checked(db: AsyncSession, body: CampaignIn) -> dict[str, object]:
    if body.auto and body.audience not in AUTO:
        raise AppError("Nhóm này không gửi tự động được")
    if body.audience == "debut" and not body.auto:
        raise AppError("Nhóm vừa xong chuyến đầu chỉ dùng cho tin tự động")
    if body.auto and body.send_at:
        raise AppError("Tin tự động gửi theo từng khách, không hẹn giờ")
    opens, closes = settings.MARKETING_START_HOUR, settings.MARKETING_END_HOUR
    if body.send_at and not opens <= (ensure_utc(body.send_at) + VIETNAM).hour < closes:
        raise AppError(f"Chọn giờ gửi từ {opens} đến trước {closes} giờ, giờ Việt Nam")
    posts.assert_photo(body.photo)
    code = await public_voucher(db, body.promo_code)
    templates.assert_slots(body.body, code, (templates.VOUCHER,))
    if templates.SLOT.search(body.title):
        raise AppError("Tiêu đề không có ô tự điền. Đưa mã xuống phần nội dung")
    return body.model_dump() | {"promo_code": code}


@router.get("/campaigns/rules", response_model=list[str])
async def campaign_rules(_: StaffUser = Depends(require_permission(WRITE))) -> list[str]:
    """Các giới hạn đang áp dụng khi gửi khách, kèm phần đang tạm nghỉ vì lỗi."""
    redis = get_redis()
    resting = [
        f"{name} đang lỗi nên tạm nghỉ, máy tự thử lại trong {REST_SECONDS // 60} phút."
        for key, name in ((PUSH_REST, "Dịch vụ gửi thông báo"), (REST, "Máy gửi thư"))
        if await redis.exists(key)
    ]
    return resting + [
        "Mọi khách trong nhóm đều nhận tin ở hộp thông báo trong app. "
        "Thông báo ra màn hình và email chỉ gửi cho người đã tự bật Nhận ưu đãi.",
        f"Thông báo và email: mỗi khách nhiều nhất 1 tin trong {settings.MARKETING_GAP_DAYS} ngày. "
        "Hộp thông báo không tính vào hạn này.",
        f"Tin bắt đầu đi từ {settings.MARKETING_START_HOUR} giờ "
        f"đến {settings.MARKETING_END_HOUR} giờ.",
        "Email chỉ dùng khi không gửi được thông báo, "
        f"nhiều nhất {settings.MARKETING_EMAILS_PER_DAY} thư một ngày.",
        f"Tin một lần thôi gửi thông báo và email sau {settings.MARKETING_CAMPAIGN_DAYS} ngày.",
        f"Tin nằm trong hộp {settings.INBOX_DAYS} ngày. Bấm Dừng hoặc Gỡ khỏi hộp là tin ẩn ngay.",
    ]


@router.get("/campaigns/templates", response_model=list[CampaignTemplateOut])
async def campaign_templates(
    _: StaffUser = Depends(require_permission(WRITE)),
) -> list[templates.CampaignTemplate]:
    """Tin mẫu gửi khách, gồm ba tin tự động."""
    return list(templates.CAMPAIGNS)


@router.get("/campaigns/audience", response_model=AudienceOut)
async def count_audience(
    audience: Audience,
    auto: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> AudienceOut:
    """Nhóm có bao nhiêu khách, bao nhiêu người đã đồng ý nhận."""

    def tally(when: ColumnElement[bool]) -> ColumnElement[int]:
        return func.coalesce(func.sum(case((when, 1), else_=0)), 0)

    total, push, email = (
        await db.execute(
            select(func.count(User.id), tally(_by_push), tally(and_(_by_email, ~_by_push)))
            .outerjoin(done_trips, done_trips.c.rider_id == User.id)
            .where(*_group(audience, auto))
        )
    ).one()
    return AudienceOut(total=total, agreed=push + email, push=push, email=email)


@router.get("/campaigns", response_model=list[CampaignOut])
async def list_campaigns(
    db: AsyncSession = Depends(get_db), _: StaffUser = Depends(require_permission(WRITE))
) -> list[CampaignOut]:
    """Tin gửi khách kèm kết quả."""
    rows = await db.scalars(
        select(MarketingCampaign)
        .order_by(
            MarketingCampaign.state != "pending",
            MarketingCampaign.state != "approved",
            MarketingCampaign.created_at.desc(),
        )
        .limit(100)
    )
    return await _outs(db, list(rows))


@router.post("/campaigns", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
async def add_campaign(
    body: CampaignIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(WRITE)),
) -> CampaignOut:
    """Soạn tin gửi khách. Chưa gửi gì cho tới khi Boss duyệt."""
    row = MarketingCampaign(**await _checked(db, body), state="draft", created_by=staff.id)
    db.add(row)
    return await _one(db, row)


@router.put("/campaigns/{campaign_id}", response_model=CampaignOut)
async def edit_campaign(
    campaign_id: uuid.UUID,
    body: CampaignIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> CampaignOut:
    """Sửa tin chưa duyệt. Đang chờ duyệt mà sửa thì về bản nháp, phải trình lại."""
    data = await _checked(db, body)
    row = await _locked(db, campaign_id)
    if row.state not in EDITABLE:
        raise ConflictError("Tin đã duyệt thì không sửa được. Dừng tin này rồi soạn tin mới")
    old = row.photo
    for field, value in data.items():
        setattr(row, field, value)
    row.state = "draft"
    out = await _one(db, row)
    if old != row.photo:
        await posts.drop_photo(db, old)
    return out


@router.post("/campaigns/{campaign_id}/submit", response_model=CampaignOut)
async def submit_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> CampaignOut:
    """Trình Boss duyệt."""
    row = await _locked(db, campaign_id)
    if row.state not in ("draft", "rejected"):
        raise ConflictError("Tin này đã trình hoặc đã gửi")
    row.state, row.review_note = "pending", None
    return await _one(db, row)


@router.post("/campaigns/{campaign_id}/approve", response_model=CampaignOut)
async def approve_campaign(
    campaign_id: uuid.UUID,
    body: ApproveIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(SEND)),
) -> CampaignOut:
    """Duyệt là bắt đầu gửi. Tin tự động thì chạy tới khi dừng."""
    row = await _locked(db, campaign_id)
    if row.state != "pending":
        raise ConflictError("Tin này không còn chờ duyệt")
    if ensure_utc(row.updated_at) != ensure_utc(body.seen):
        raise ConflictError("Tin vừa được sửa. Tải lại rồi đọc bản mới trước khi duyệt")
    await public_voucher(db, row.promo_code, live=True)
    row.state, row.approved_by, row.approved_at = "approved", staff.id, now()
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Đang có tin tự động khác cho nhóm này. Dừng tin cũ trước") from exc
    return await _one(db, row)


@router.post("/campaigns/{campaign_id}/reject", response_model=CampaignOut)
async def reject_campaign(
    campaign_id: uuid.UUID,
    body: RejectIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(SEND)),
) -> CampaignOut:
    """Trả lại tin kèm lý do để người soạn sửa."""
    row = await _locked(db, campaign_id)
    if row.state != "pending":
        raise ConflictError("Tin này không còn chờ duyệt")
    row.state, row.review_note = "rejected", body.reason
    return await _one(db, row)


@router.post("/campaigns/{campaign_id}/stop", response_model=CampaignOut)
async def stop_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> CampaignOut:
    """Dừng gửi và ẩn tin khỏi hộp thông báo của mọi khách. Bản nháp thì bỏ luôn."""
    row = await _locked(db, campaign_id)
    if row.state == "stopped" or (row.state == "done" and row.inbox_at is None):
        raise ConflictError("Tin này đã xong hoặc đã dừng")
    row.state = "stopped"
    return await _one(db, row)


async def send_due(db: AsyncSession) -> int:
    hour = (now() + VIETNAM).hour
    if not settings.MARKETING_START_HOUR <= hour < settings.MARKETING_END_HOUR:
        return 0
    redis = get_redis()
    if not await redis.set(LOCK, "1", nx=True, ex=300):
        return 0
    sent = 0
    broken: Exception | None = None
    try:
        deadline = time.monotonic() + BUSY_SECONDS
        ids = list(
            await db.scalars(
                select(MarketingCampaign.id)
                .where(
                    MarketingCampaign.state == "approved",
                    or_(MarketingCampaign.send_at.is_(None), MarketingCampaign.send_at <= now()),
                )
                .order_by(MarketingCampaign.auto, MarketingCampaign.approved_at)
            )
        )
        for campaign_id in ids:
            try:
                sent += await _run(db, campaign_id, deadline)
            except Exception as exc:
                await db.rollback()
                broken = exc
    finally:
        await redis.delete(LOCK)
    if broken is not None:
        raise broken
    return sent


async def _run(db: AsyncSession, campaign_id: uuid.UUID, deadline: float) -> int:
    row = await db.get(MarketingCampaign, campaign_id)
    if row is None:
        return 0
    try:
        await public_voucher(db, row.promo_code, live=True)
    except AppError as exc:
        await db.refresh(row, with_for_update=True)
        if row.state == "approved":
            kept = row.inbox_at is not None and not row.auto
            row.state = "done" if kept else "stopped"
            row.review_note = f"{'Thôi gửi' if kept else 'Tự dừng'}: {exc.message}"
        await db.commit()
        return 0
    if not await _fill(db, row):
        return 0
    recently = now() - timedelta(days=settings.MARKETING_GAP_DAYS)
    ways = [
        way
        for way, open_ in (
            (_by_push, not await get_redis().exists(PUSH_REST)),
            (and_(_by_email, ~_by_push), await _mail_left() > 0),
        )
        if open_
    ]
    sent = 0
    ids = list(
        await db.scalars(
            select(User.id)
            .outerjoin(done_trips, done_trips.c.rider_id == User.id)
            .where(
                *_waiting(row),
                or_(false(), *ways),
                ~exists().where(MarketingSend.user_id == User.id, MarketingSend.sent_at > recently),
            )
            .order_by(User.created_at)
            .limit(500)
        )
    )
    for user_id in ids:
        if time.monotonic() > deadline:
            return sent
        await db.refresh(row)
        if row.state != "approved":
            return sent
        sent += await _send(db, row, user_id)
    if not row.auto:
        await _finish(db, row)
    return sent


async def _fill(db: AsyncSession, row: MarketingCampaign) -> bool:
    if row.inbox_at is not None and not row.auto:
        return True
    await db.refresh(row, with_for_update=True)
    if row.state != "approved":
        await db.rollback()
        return False
    at = now()
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    await db.execute(
        insert(MarketingInbox)
        .from_select(
            ["campaign_id", "user_id", "created_at"],
            select(literal(row.id, Uuid()), User.id, literal(at, DateTime(timezone=True)))
            .outerjoin(done_trips, done_trips.c.rider_id == User.id)
            .where(
                *_group(row.audience, row.auto),
                ~exists().where(
                    MarketingInbox.campaign_id == row.id, MarketingInbox.user_id == User.id
                ),
            ),
        )
        .on_conflict_do_nothing()
    )
    row.inbox_at = row.inbox_at or at
    if row.inbox_only and not row.auto:
        row.state = "done"
    await db.commit()
    return not row.inbox_only


async def _finish(db: AsyncSession, row: MarketingCampaign) -> None:
    began = max(ensure_utc(at) for at in (row.approved_at, row.send_at) if at is not None)
    left = await db.scalar(
        select(func.count(User.id))
        .outerjoin(done_trips, done_trips.c.rider_id == User.id)
        .where(*_waiting(row), or_(_by_push, _by_email))
    )
    if left and now() <= began + timedelta(days=settings.MARKETING_CAMPAIGN_DAYS):
        return
    await db.refresh(row, with_for_update=True)
    if row.state != "approved":
        await db.rollback()
        return
    row.state = "done"
    if left:
        row.review_note = f"Hết {settings.MARKETING_CAMPAIGN_DAYS} ngày gửi, còn {left} người đã đồng ý mà chưa tới lượt"
    await db.commit()


async def _send(db: AsyncSession, row: MarketingCampaign, user_id: uuid.UUID) -> int:
    user = await db.get(User, user_id, populate_existing=True)
    if user is None or user.status is not UserStatus.ACTIVE:
        return 0
    push = user.offers_push and bool(await notifications.active_tokens(db, user.id))
    redis = get_redis()
    if push and await redis.exists(PUSH_REST):
        return 0
    if not push and not (_mailable(user) and await _mail_left() > 0):
        return 0
    claim = MarketingSend(id=uuid.uuid4(), campaign_id=row.id, user_id=user.id, sent_at=now())
    db.add(claim)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        await db.refresh(row)
        return 0
    pushed: notifications.PushOutcome = "gone"
    if push:
        pushed, _ = await notifications.push_outcome(
            db,
            user.id,
            title=row.title,
            body=words(row),
            data={
                "type": "offer",
                "send": str(claim.id),
                "item": str(row.id),
                "screen": screen_of(row),
                "code": row.promo_code or "",
            },
        )
    if pushed == "sent":
        await redis.delete(PUSH_MISSES)
        claim.via = "push"
        await db.commit()
        return 1
    if pushed == "down" or (pushed != "gone" and await redis.incr(PUSH_MISSES) >= PUSH_PATIENCE):
        await redis.set(PUSH_REST, "1", ex=REST_SECONDS)
    if pushed == "down":
        await db.delete(claim)
        await db.commit()
    if pushed in ("down", "unsure"):
        return 0
    await db.refresh(user)
    if not _mailable(user):
        return 0
    outcome = await _mail(user.login_email or "", row, claim.id)
    if outcome == "sent":
        claim.via = "email"
    elif outcome == "later" and pushed == "gone":
        await db.delete(claim)
    await db.commit()
    return int(outcome == "sent")


def _mailable(user: User) -> bool:
    return user.status is UserStatus.ACTIVE and user.offers_email and bool(user.login_email)


def screen_of(row: MarketingCampaign) -> Screen:
    if row.screen:
        return cast(Screen, row.screen)
    return "promotions" if row.promo_code else SCREENS.get(row.audience, "search")


def words(row: MarketingCampaign) -> str:
    if row.promo_code and templates.VOUCHER not in row.body:
        return f"{row.body} Mã {row.promo_code}."
    return row.body.replace(templates.VOUCHER, row.promo_code or "")


def _counter() -> str:
    return f"email:marketing:{service.today():%Y%m%d}"


async def _mail_left() -> int:
    redis = get_redis()
    if not mailer.configured() or await redis.exists(REST):
        return 0
    if await email_login.sent_today(redis) >= settings.EMAIL_MAX_PER_DAY // 2:
        return 0
    return settings.MARKETING_EMAILS_PER_DAY - int(await redis.get(_counter()) or 0)


async def _mail(
    to: str, row: MarketingCampaign, send_id: uuid.UUID
) -> Literal["sent", "missed", "later"]:
    if await _mail_left() <= 0:
        return "later"
    redis = get_redis()
    if await redis.incr(_counter()) == 1:
        await redis.expire(_counter(), 2 * 86400)
    base = settings.PUBLIC_BASE_URL.rstrip("/")
    stop = f"{base}/t/ngung/{send_id}"
    lines = [
        words(row),
        f"Xem thêm: {base}/t/m/{send_id}",
        "\n".join(
            part
            for part in (
                "--",
                settings.COMPANY_NAME or "GoAn, lái hộ ở Đà Nẵng",
                settings.COMPANY_ADDRESS,
                settings.COMPANY_HOTLINE and f"Điện thoại {settings.COMPANY_HOTLINE}",
                "Bạn nhận thư này vì đã bật Nhận ưu đãi qua email trong app GoAn.",
                f"Ngừng nhận thư ưu đãi: {stop}",
            )
            if part
        ),
    ]
    try:
        await email_login.consume_daily_budget(redis)
        await mailer.send_note(to, f"[QC] {row.title}", "\n\n".join(lines), unsubscribe=stop)
    except AppError:
        return "later"
    except mailer.EmailError as exc:
        if not exc.bad_address:
            await redis.set(REST, "1", ex=REST_SECONDS)
        return "later" if exc.unsent else "missed"
    return "sent"
