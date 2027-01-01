import uuid
from typing import Literal, Self
from urllib.parse import urlsplit

from fastapi import Depends, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import ConflictError, NotFoundError
from app.database import get_db
from app.deps import get_current_rider, require_permission
from app.domains.company.ledger import lock_ledger
from app.domains.company.marketing import posts
from app.domains.company.marketing.base import WRITE, rider_router, router
from app.domains.company.marketing.campaigns import Screen
from app.domains.company.models import MarketingBanner
from app.domains.company.schemas import Line, Optional
from app.domains.iam.models import StaffUser
from app.domains.users.models import User

Theme = Literal["sea", "night", "sunset", "mint"]
Art = Literal[
    "car", "party", "clock", "calendar", "home", "gift", "ticket", "steering", "charger", "shield"
]


class BannerIn(BaseModel):
    title: Line = Field(min_length=3, max_length=40)
    line: Optional = Field(default=None, max_length=60)
    theme: Theme = "sea"
    art: Art = "car"
    photo: str | None = Field(
        default=None,
        pattern=posts.PHOTO_NAME,
        description="Ảnh phủ kín banner; có ảnh thì app không vẽ chữ và hình",
    )
    show_button: bool = Field(default=True, description="Tắt thì banner chỉ treo, không bấm được")
    button: Optional = Field(
        default=None, max_length=24, description="Chữ trên nút, trống thì lấy tên màn"
    )
    screen: Screen = Field(default="search", description="Nút mở màn nào khi không có link")
    link: Optional = Field(default=None, max_length=500, description="Link https mở khi bấm nút")
    active: bool = True
    position: int = Field(default=1, ge=1, le=99)

    @model_validator(mode="after")
    def check_link(self) -> Self:
        if not self.show_button or self.link is None:
            return self
        try:
            parts = urlsplit(self.link)
            good = parts.scheme == "https" and "." in (parts.hostname or "")
            good = good and parts.username is None
        except ValueError:
            good = False
        if not good or any(c.isspace() or c in "<>\"'\\" for c in self.link):
            raise ValueError("Link của nút phải bắt đầu bằng https:// và là địa chỉ đầy đủ")
        if not self.button:
            raise ValueError("Nút mở link thì phải có chữ trên nút")
        return self


class BannerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    line: str | None
    theme: Theme
    art: Art
    show_button: bool
    button: str | None
    screen: Screen
    link: str | None
    photo_url: str | None = None


class OpsBannerOut(BannerOut):
    photo: str | None
    active: bool
    position: int


class OpsBannerList(BaseModel):
    limit: int
    items: list[OpsBannerOut]


def _url(row: MarketingBanner) -> dict[str, str | None]:
    base = settings.PUBLIC_BASE_URL.rstrip("/")
    return {
        "photo_url": f"{base}/api/v1/public/site/marketing-photo/{row.photo}" if row.photo else None
    }


def _ops(row: MarketingBanner) -> OpsBannerOut:
    return OpsBannerOut.model_validate(row).model_copy(update=_url(row))


async def _find(db: AsyncSession, banner_id: uuid.UUID) -> MarketingBanner:
    row = await db.get(MarketingBanner, banner_id, with_for_update=True)
    if row is None:
        raise NotFoundError("Không tìm thấy banner này")
    return row


@rider_router.get("/banners", response_model=list[BannerOut])
async def home_banners(
    _: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> list[BannerOut]:
    """Dải banner ở trang chủ app khách, dưới hàng dịch vụ."""
    rows = await db.scalars(
        select(MarketingBanner)
        .where(MarketingBanner.active.is_(True))
        .order_by(MarketingBanner.position, MarketingBanner.created_at)
        .limit(settings.HOME_BANNERS_MAX)
    )
    return [BannerOut.model_validate(r).model_copy(update=_url(r)) for r in rows]


@router.get("/banners", response_model=OpsBannerList)
async def list_banners(
    db: AsyncSession = Depends(get_db), _: StaffUser = Depends(require_permission(WRITE))
) -> OpsBannerList:
    """Mọi banner trang chủ, cả banner đang ẩn."""
    rows = await db.scalars(
        select(MarketingBanner).order_by(MarketingBanner.position, MarketingBanner.created_at)
    )
    return OpsBannerList(limit=settings.HOME_BANNERS_MAX, items=[_ops(r) for r in rows])


@router.post("/banners", response_model=OpsBannerOut, status_code=status.HTTP_201_CREATED)
async def add_banner(
    body: BannerIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> OpsBannerOut:
    """Thêm banner. Đủ số tối đa, kể cả banner đang ẩn, thì phải xoá bớt trước."""
    posts.assert_photo(body.photo)
    await lock_ledger(db)
    count = await db.scalar(select(func.count()).select_from(MarketingBanner)) or 0
    if count >= settings.HOME_BANNERS_MAX:
        raise ConflictError(f"Tối đa {settings.HOME_BANNERS_MAX} banner. Xoá bớt rồi thêm lại")
    row = MarketingBanner(**body.model_dump())
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _ops(row)


@router.put("/banners/{banner_id}", response_model=OpsBannerOut)
async def edit_banner(
    banner_id: uuid.UUID,
    body: BannerIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> OpsBannerOut:
    row = await _find(db, banner_id)
    old = row.photo
    if body.photo != old:
        posts.assert_photo(body.photo)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    if old != row.photo:
        await posts.drop_photo(db, old)
    return _ops(row)


@router.delete("/banners/{banner_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_banner(
    banner_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> None:
    row = await _find(db, banner_id)
    photo = row.photo
    await db.delete(row)
    await db.commit()
    await posts.drop_photo(db, photo)
