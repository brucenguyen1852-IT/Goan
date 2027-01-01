import asyncio
import secrets
import time as clock
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path as FilePath
from typing import Annotated, Literal

from fastapi import Depends, Path, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.images import sniff
from app.core.timeutil import ensure_utc
from app.database import get_db
from app.deps import require_permission
from app.domains.company import service
from app.domains.company.ledger import one_at_a_time
from app.domains.company.marketing import channels, templates
from app.domains.company.marketing.base import (
    VIETNAM,
    WRITE,
    Page,
    link_url,
    now,
    public_router,
    public_voucher,
    router,
)
from app.domains.company.models import (
    MarketingBanner,
    MarketingCampaign,
    MarketingHit,
    MarketingLink,
    MarketingPost,
)
from app.domains.company.schemas import Line, Optional, Text
from app.domains.iam.models import StaffUser
from app.integrations import facebook

PHOTOS = FilePath("var/marketing-photos")
PHOTO_MAX_BYTES = 4 * 1024 * 1024
PHOTO_TYPES = {"jpg": "image/jpeg", "png": "image/png"}
PHOTO_NAME = r"^[0-9a-f]{32}\.(jpg|png)$"
GOOGLE_MAX = 1500
STARTER_LOCK = 20260046
LATE = timedelta(hours=2)
STUCK = timedelta(minutes=10)
STATS_DAYS = 30
PER_RUN = 3
BUSY_SECONDS = 20
OPEN = ("draft", "scheduled", "failed", "unsure")
State = Literal["draft", "scheduled", "publishing", "posted", "failed", "unsure"]


class PostIn(BaseModel):
    channel: channels.Profile
    title: Line = Field(min_length=3, max_length=120, description="Tên để nhận ra trong lịch")
    body: Text = Field(min_length=3, max_length=2000)
    note: Optional = Field(default=None, max_length=600, description="Cách quay, cách chụp")
    photo: str | None = Field(default=None, pattern=PHOTO_NAME)
    page: Page = "/gioi-thieu"
    promo_code: Optional = Field(default=None, max_length=32)
    publish_at: AwareDatetime | None = None
    scheduled: bool = Field(default=False, description="true là hẹn giờ đăng, false là bản nháp")


class PostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    channel: channels.Profile
    title: str
    body: str
    note: str | None
    photo: str | None
    publish_at: datetime | None
    state: State
    posted_at: datetime | None
    external_id: str | None = Field(description="Có khi máy đăng; null là chưa đăng hoặc đăng tay")
    external_url: str | None
    views: int | None
    likes: int | None
    error: str | None
    text: str = Field(default="", description="Nội dung đã điền giá, link và mã để đăng")
    page: str = ""
    promo_code: str | None = None
    link: str = ""
    visits: int = 0
    downloads: int = 0


class PostedIn(BaseModel):
    url: Text = Field(min_length=12, max_length=500, description="Link bài đã đăng")


class PhotoOut(BaseModel):
    photo: str
    url: str


class SlotOut(BaseModel):
    slot: str
    label: str
    value: str | None = Field(description="Giá trị lúc này; null là tuỳ từng bài")


class TemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    channel: channels.Profile
    title: str
    body: str
    note: str
    headline: str
    page: str
    voucher: bool


class TemplateList(BaseModel):
    slots: list[SlotOut]
    items: list[TemplateOut]


async def _outs(db: AsyncSession, posts: list[MarketingPost]) -> list[PostOut]:
    if not posts:
        return []
    links = {
        row.id: row
        for row in await db.scalars(
            select(MarketingLink).where(MarketingLink.id.in_([p.link_id for p in posts]))
        )
    }
    taps = dict(
        (
            await db.execute(
                select(MarketingHit.code, func.sum(MarketingHit.downloads))
                .where(MarketingHit.code.in_([row.code for row in links.values()]))
                .group_by(MarketingHit.code)
            )
        )
        .tuples()
        .all()
    )
    filled = await templates.values(db)
    out = []
    for post in posts:
        link = links[post.link_id]
        item = PostOut.model_validate(post)
        item.text = templates.fill(post.body, filled, link)
        item.page, item.promo_code, item.link = link.page, link.promo_code, link_url(link.code)
        item.visits, item.downloads = link.visits, taps.get(link.code, 0)
        out.append(item)
    return out


async def _one(db: AsyncSession, post: MarketingPost) -> PostOut:
    await db.refresh(post)
    return (await _outs(db, [post]))[0]


async def _open(db: AsyncSession, post_id: uuid.UUID) -> MarketingPost:
    row = await db.scalar(
        select(MarketingPost).where(MarketingPost.id == post_id).with_for_update()
    )
    if row is None:
        raise NotFoundError("Không tìm thấy bài này")
    if row.state not in OPEN and (row.state != "posted" or row.external_id):
        raise ConflictError(
            "Bài đang được đăng, đợi một phút" if row.state == "publishing" else "Bài này đã đăng"
        )
    return row


async def _checked(db: AsyncSession, body: PostIn) -> str | None:
    code = await public_voucher(db, body.promo_code)
    templates.assert_slots(body.body, code)
    if body.channel == "google" and len(body.body) > GOOGLE_MAX:
        raise AppError(f"Bài trên Google dài tối đa {GOOGLE_MAX} chữ")
    assert_photo(body.photo)
    if body.scheduled:
        if body.publish_at is None:
            raise AppError("Chọn ngày giờ đăng")
        if body.publish_at < now() - timedelta(minutes=5):
            raise AppError("Giờ đăng đã qua")
    return code


def assert_photo(name: str | None) -> None:
    if name and not (PHOTOS / name).is_file():
        raise AppError("Ảnh không còn trên máy chủ, chọn lại ảnh")


async def drop_photo(db: AsyncSession, name: str | None) -> None:
    for model in (MarketingPost, MarketingCampaign, MarketingBanner):
        if not name or await db.scalar(select(model.id).where(model.photo == name).limit(1)):
            return
    (PHOTOS / str(name)).unlink(missing_ok=True)


def _store(name: str, data: bytes) -> None:
    PHOTOS.mkdir(parents=True, exist_ok=True)
    (PHOTOS / name).write_bytes(data)


@router.get("/templates", response_model=TemplateList)
async def list_templates(
    db: AsyncSession = Depends(get_db), _: StaffUser = Depends(require_permission(WRITE))
) -> TemplateList:
    """Mẫu bài có sẵn và các ô tự điền theo bảng giá đang chạy."""
    filled = await templates.values(db)
    return TemplateList(
        slots=[
            SlotOut(slot=slot, label=label, value=filled.get(slot))
            for slot, label in templates.SLOTS.items()
        ],
        items=[TemplateOut.model_validate(t) for t in templates.TEMPLATES],
    )


@router.get("/posts", response_model=list[PostOut])
async def list_posts(
    since: Annotated[date, Query(description="Ngày đầu của khoảng xem, giờ Việt Nam")],
    until: Annotated[date, Query(description="Ngày cuối, tính cả ngày này")],
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> list[PostOut]:
    """Bài trong khoảng ngày, kèm bài chưa chọn ngày và bài đang cần xử lý."""
    if not timedelta(0) <= until - since <= timedelta(days=62):
        raise AppError("Chọn khoảng ngày tối đa hai tháng")
    start = datetime.combine(since, time(), timezone.utc) - VIETNAM
    end = datetime.combine(until, time(), timezone.utc) + timedelta(days=1) - VIETNAM
    at = func.coalesce(MarketingPost.posted_at, MarketingPost.publish_at)
    rows = await db.scalars(
        select(MarketingPost)
        .where(or_(and_(at >= start, at < end), at.is_(None), needs_hand()))
        .order_by(at.is_(None), at, MarketingPost.created_at)
        .limit(300)
    )
    return await _outs(db, list(rows))


def needs_hand() -> ColumnElement[bool]:
    return or_(
        MarketingPost.state.in_(("failed", "unsure")),
        and_(MarketingPost.state == "scheduled", MarketingPost.publish_at < now() - STUCK),
    )


@router.post("/posts", response_model=PostOut, status_code=status.HTTP_201_CREATED)
async def add_post(
    body: PostIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(WRITE)),
) -> PostOut:
    """Soạn bài hoặc hẹn giờ. Mỗi bài tự có link đếm riêng."""
    code = await _checked(db, body)
    post = _new(body, code, staff)
    db.add_all(post)
    await db.commit()
    return await _one(db, post[1])


def _new(body: PostIn, code: str | None, staff: StaffUser) -> tuple[MarketingLink, MarketingPost]:
    link = MarketingLink(
        id=uuid.uuid4(),
        code=secrets.token_hex(4),
        name=body.title,
        channel=body.channel,
        page=body.page,
        promo_code=code,
        visits=0,
        created_by=staff.id,
    )
    return link, MarketingPost(
        channel=body.channel,
        title=body.title,
        body=body.body,
        note=body.note,
        photo=body.photo,
        link_id=link.id,
        publish_at=body.publish_at,
        state="scheduled" if body.scheduled else "draft",
        created_by=staff.id,
    )


@router.post("/posts/starter", response_model=list[PostOut], status_code=status.HTTP_201_CREATED)
async def add_starter_posts(
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(WRITE)),
) -> list[PostOut]:
    """Nạp bản nháp cho đủ 12 bài trong 4 tuần tới. Bài đã có, giờ đã có bài thì bỏ qua, chưa bài nào tự đăng."""
    await one_at_a_time(db, STARTER_LOCK)
    times = templates.starter_times(service.today())
    ahead = (
        await db.execute(
            select(MarketingPost.title, MarketingPost.publish_at).where(
                or_(
                    MarketingPost.publish_at >= times[0],
                    and_(MarketingPost.publish_at.is_(None), MarketingPost.state == "draft"),
                )
            )
        )
    ).tuples()
    titles, busy = set(), set()
    for title, at in ahead:
        titles.add(title)
        busy.add(at and ensure_utc(at))
    missing = [t for t in templates.STARTER if t.title not in titles]
    free = [at for at in times if at not in busy]
    if not missing or not free:
        raise ConflictError("Lịch mẫu đã có đủ trong các tuần tới")
    made = [
        _new(
            PostIn.model_validate(
                {
                    "channel": t.channel,
                    "title": t.title,
                    "body": t.body,
                    "note": t.note,
                    "page": t.page,
                    "publish_at": at,
                }
            ),
            None,
            staff,
        )
        for t, at in zip(missing, free, strict=False)
    ]
    db.add_all([link for link, _ in made])
    await db.flush()
    db.add_all([post for _, post in made])
    await db.commit()
    return await _outs(db, [post for _, post in made])


@router.post("/posts/photo", response_model=PhotoOut, status_code=status.HTTP_201_CREATED)
async def upload_post_photo(
    file: UploadFile, _: StaffUser = Depends(require_permission(WRITE))
) -> PhotoOut:
    """Tải ảnh lên trước, lấy tên ảnh gắn vào bài."""
    data = await file.read(PHOTO_MAX_BYTES + 1)
    if len(data) > PHOTO_MAX_BYTES:
        raise AppError("Ảnh quá 4 MB, chọn ảnh nhỏ hơn")
    ext = sniff(data)
    if ext not in PHOTO_TYPES:
        raise AppError("Chỉ nhận ảnh JPG hoặc PNG")
    name = f"{uuid.uuid4().hex}.{ext}"
    await asyncio.to_thread(_store, name, data)
    return PhotoOut(photo=name, url=f"/api/v1/public/site/marketing-photo/{name}")


@public_router.get("/marketing-photo/{name}")
async def post_photo_file(name: str = Path(pattern=PHOTO_NAME)) -> FileResponse:
    path = PHOTOS / name
    if not path.is_file():
        raise NotFoundError("Không tìm thấy ảnh")
    return FileResponse(
        path,
        media_type=PHOTO_TYPES[name.rsplit(".", 1)[-1]],
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.put("/posts/{post_id}", response_model=PostOut)
async def edit_post(
    post_id: uuid.UUID,
    body: PostIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> PostOut:
    """Sửa bài chưa đăng, hẹn giờ hoặc đưa về bản nháp."""
    code = await _checked(db, body)
    row = await _open(db, post_id)
    old = row.photo
    for field in ("channel", "title", "body", "note", "photo", "publish_at"):
        setattr(row, field, getattr(body, field))
    row.state, row.error = "scheduled" if body.scheduled else "draft", None
    row.posted_at = row.external_url = None
    await db.execute(
        update(MarketingLink)
        .where(MarketingLink.id == row.link_id)
        .values(name=body.title, channel=body.channel, page=body.page, promo_code=code)
    )
    await db.commit()
    if old != row.photo:
        await drop_photo(db, old)
    return await _one(db, row)


@router.post("/posts/{post_id}/posted", response_model=PostOut)
async def mark_posted(
    post_id: uuid.UUID,
    body: PostedIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> PostOut:
    """Ghi link bài đã đăng tay. Dán nhầm thì dán lại được."""
    row = await _open(db, post_id)
    row.external_url = channels.assert_url(row.channel, body.url)
    await _close(db, row)
    await db.commit()
    return await _one(db, row)


@router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> None:
    """Xoá bài máy chưa đăng. Link của bài ngừng đếm nhưng vẫn mở được trang."""
    row = await _open(db, post_id)
    link = await db.get(MarketingLink, row.link_id)
    photo = row.photo
    await db.delete(row)
    await db.flush()
    if link is not None:
        if link.visits:
            link.closed_at = now()
        else:
            await db.delete(link)
    await db.commit()
    await drop_photo(db, photo)


async def _close(db: AsyncSession, row: MarketingPost) -> None:
    link = await db.get(MarketingLink, row.link_id)
    if link is not None:
        row.body = templates.fill(row.body, await templates.values(db), link)
    row.state, row.posted_at, row.error = "posted", row.posted_at or now(), None


async def publish_due(db: AsyncSession) -> int:
    await db.execute(
        update(MarketingPost)
        .where(MarketingPost.state == "publishing", MarketingPost.updated_at < now() - STUCK)
        .values(state="unsure", error="Máy chủ dừng giữa chừng. Mở trang xem bài đã lên chưa")
    )
    await db.commit()
    done = 0
    for _ in range(PER_RUN):
        page = await channels.facebook_page(db)
        if page is None:
            break
        row = await db.scalar(
            select(MarketingPost)
            .where(
                MarketingPost.channel == "facebook",
                MarketingPost.state == "scheduled",
                MarketingPost.publish_at <= now(),
            )
            .order_by(MarketingPost.publish_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if row is None:
            break
        done += await _publish(db, row, *page)
    return done


async def _publish(db: AsyncSession, row: MarketingPost, page_id: str, token: str) -> int:
    link = await db.get(MarketingLink, row.link_id)
    photo = PHOTOS / row.photo if row.photo else None
    try:
        if link is None:
            raise AppError("Bài mất link đếm, soạn lại")
        if row.publish_at is not None and ensure_utc(row.publish_at) < now() - LATE:
            raise AppError("Quá giờ hẹn hơn 2 tiếng nên GoAn không tự đăng. Hẹn lại giờ khác")
        await public_voucher(db, link.promo_code, live=True)
        if photo is not None and not photo.is_file():
            raise AppError("Ảnh của bài không còn trên máy chủ")
        text = templates.fill(row.body, await templates.values(db), link)
    except AppError as exc:
        row.state, row.error = "failed", exc.message
        await db.commit()
        return 0
    row.state = "publishing"
    await db.commit()
    try:
        data = await asyncio.to_thread(photo.read_bytes) if photo is not None else None
        post_id = await facebook.publish(
            page_id, token, text=text, link=link_url(link.code), photo=data
        )
    except facebook.FacebookError as exc:
        row.state = "unsure" if exc.unsure else "failed"
        row.error = (
            f"{exc}. Mở trang Facebook xem bài đã lên chưa rồi mới đăng lại"
            if exc.unsure
            else str(exc)
        )[:300]
        if exc.expired:
            await channels.mark_dead(db, str(exc))
        await db.commit()
        return 0
    await _close(db, row)
    row.external_id = post_id
    row.external_url = f"https://www.facebook.com/{post_id}"
    await db.commit()
    return 1


async def refresh_stats(db: AsyncSession) -> int:
    page = await channels.facebook_page(db)
    if page is None:
        return 0
    rows = await db.scalars(
        select(MarketingPost)
        .where(
            MarketingPost.external_id.is_not(None),
            MarketingPost.posted_at > now() - timedelta(days=STATS_DAYS),
        )
        .order_by(MarketingPost.posted_at.desc())
        .limit(30)
    )
    seen, started = 0, clock.monotonic()
    for row in list(rows):
        if clock.monotonic() - started > BUSY_SECONDS:
            break
        views, likes = await facebook.stats(row.external_id or "", page[1])
        row.views = row.views if views is None else views
        row.likes = row.likes if likes is None else likes
        await db.commit()
        seen += views is not None
    return seen
