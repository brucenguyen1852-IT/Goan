from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.security import decrypt_national_id, encrypt_national_id
from app.database import get_db
from app.deps import require_permission
from app.domains.company.marketing.base import WRITE, public_router, router
from app.domains.company.models import MarketingChannel
from app.domains.company.schemas import Optional
from app.domains.iam.models import StaffUser

Profile = Literal["facebook", "tiktok", "google"]
PROFILES: tuple[Profile, ...] = ("facebook", "tiktok", "google")
HOSTS: dict[str, tuple[str, ...]] = {
    "facebook": ("facebook.com", "fb.com", "fb.me"),
    "tiktok": ("tiktok.com",),
    "google": ("google.com", "google.com.vn", "g.page", "goo.gl", "share.google"),
}


def assert_url(channel: str, url: str | None) -> str | None:
    if not url:
        return None
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        host, parts = "", None
    if (
        parts is None
        or parts.scheme != "https"
        or parts.username is not None
        or any(c.isspace() or c in "<>\"'\\" for c in url)
        or not any(host == h or host.endswith(f".{h}") for h in HOSTS[channel])
    ):
        raise AppError(f"Link phải bắt đầu bằng https:// và thuộc {HOSTS[channel][0]}")
    return url


class ChannelIn(BaseModel):
    url: Optional = Field(default=None, max_length=300)
    review_url: Optional = Field(default=None, max_length=300, description="Chỉ dùng cho Google")


class ChannelOut(BaseModel):
    key: Profile
    url: str | None = None
    review_url: str | None = None
    connected: bool = Field(default=False, description="GoAn tự đăng bài được lên kênh này")
    page_name: str | None = None
    error: str | None = None


class SocialLink(BaseModel):
    key: Profile
    url: str


def _out(key: Profile, row: MarketingChannel | None) -> ChannelOut:
    if row is None:
        return ChannelOut(key=key)
    return ChannelOut(
        key=key,
        url=row.url,
        review_url=row.review_url,
        connected=bool(row.token_encrypted and not row.error),
        page_name=row.page_name,
        error=row.error,
    )


async def facebook_page(db: AsyncSession) -> tuple[str, str] | None:
    row = await db.get(MarketingChannel, "facebook")
    if row is None or row.error or not (row.page_id and row.token_encrypted):
        return None
    try:
        return row.page_id, decrypt_national_id(row.token_encrypted)
    except ValueError:
        row.error = "Máy chủ không đọc được khoá đã lưu, cần nối lại trang"
        await db.commit()
        return None


async def mark_dead(db: AsyncSession, reason: str) -> None:
    row = await db.get(MarketingChannel, "facebook")
    if row is not None:
        row.error = reason[:300]


async def connect_facebook(db: AsyncSession, *, page_id: str, name: str, token: str) -> None:
    row = await db.get(MarketingChannel, "facebook") or MarketingChannel(key="facebook")
    row.page_id, row.page_name, row.error = page_id, name[:160], None
    row.token_encrypted = encrypt_national_id(token)
    row.url = row.url or f"https://www.facebook.com/{page_id}"
    db.add(row)
    await db.commit()


async def review_url(db: AsyncSession) -> str | None:
    return await db.scalar(
        select(MarketingChannel.review_url).where(MarketingChannel.key == "google")
    )


@router.get("/channels", response_model=list[ChannelOut])
async def list_channels(
    db: AsyncSession = Depends(get_db), _: StaffUser = Depends(require_permission(WRITE))
) -> list[ChannelOut]:
    """Trang Facebook, TikTok, Google của GoAn và tình trạng nối."""
    return [_out(key, await db.get(MarketingChannel, key)) for key in PROFILES]


@router.put("/channels/{key}", response_model=ChannelOut)
async def save_channel(
    key: Profile,
    body: ChannelIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> ChannelOut:
    """Lưu link trang. Link hiện ngay ở chân website; link xin đánh giá hiện trong app khách."""
    row = await db.get(MarketingChannel, key) or MarketingChannel(key=key)
    row.url = assert_url(key, body.url)
    row.review_url = assert_url(key, body.review_url) if key == "google" else None
    db.add(row)
    await db.commit()
    return _out(key, row)


@public_router.get("/links", response_model=list[SocialLink])
async def social_links(
    response: Response, db: AsyncSession = Depends(get_db)
) -> list[MarketingChannel]:
    """Link các trang mạng xã hội để hiện ở chân website."""
    response.headers["Cache-Control"] = "public, max-age=300"
    rows = await db.scalars(
        select(MarketingChannel)
        .where(MarketingChannel.url.is_not(None))
        .order_by(MarketingChannel.key)
    )
    return list(rows)
