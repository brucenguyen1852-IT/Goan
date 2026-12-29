import asyncio
import uuid
from datetime import datetime
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.geo import haversine_m
from app.core.images import sniff
from app.database import get_db
from app.deps import get_current_rider, require_permission
from app.domains.geo.index import Spot, get_index
from app.domains.geo.router import CENTER, PlaceFound
from app.domains.iam.models import StaffUser
from app.domains.places.models import VenueBanner
from app.domains.users.models import User
from app.integrations import google_maps

router = APIRouter(prefix="/places/hot", tags=["places"])
ops_router = APIRouter(prefix="/ops/venue-banners", tags=["ops-venue-banners"])
public_router = APIRouter(prefix="/public", tags=["public"], include_in_schema=False)

WRITE = "pricing:promo:write"
PHOTOS = FilePath("var/venue-photos")
PHOTO_MAX_BYTES = 2 * 1024 * 1024
PHOTO_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
SERVICE_M = 60_000
SAME_PLACE_M = 200
Text = Annotated[str, StringConstraints(strip_whitespace=True)]


class VenueIn(BaseModel):
    name: Text = Field(min_length=2, max_length=80)
    address: Text = Field(min_length=3, max_length=255)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    dishes: Text | None = Field(default=None, max_length=120)
    sponsored: bool = Field(default=False, description="Quán trả tiền: app ghi chữ Quảng cáo")
    active: bool = True
    position: int = Field(default=1, ge=1, le=99)
    google_photo: int = Field(default=1, ge=1, le=10, description="Dùng ảnh thứ mấy của Google")

    @field_validator("lng")
    @classmethod
    def _nearby(cls, lng: float, info) -> float:
        lat = info.data.get("lat")
        if lat is not None and haversine_m(CENTER[0], CENTER[1], lat, lng) > SERVICE_M:
            raise ValueError("Toạ độ nằm ngoài vùng Đà Nẵng")
        return lng


class VenueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    address: str
    lat: float
    lng: float
    dishes: str | None
    sponsored: bool
    photo_url: str | None = Field(default=None, description="Ảnh GoAn tự tải lên")
    google: bool = Field(default=False, description="Có thể hỏi ảnh Google ở /photo")
    google_photo: int


class OpsVenueOut(VenueOut):
    active: bool
    position: int
    updated_at: datetime


class OpsVenueList(BaseModel):
    limit: int
    items: list[OpsVenueOut]


class VenuePhotoOut(BaseModel):
    url: str
    credit: str = Field(description="Tên người chụp, bắt buộc hiện cạnh ảnh")


def _public(row: VenueBanner) -> dict[str, object]:
    base = f"{settings.PUBLIC_BASE_URL.rstrip('/')}{settings.API_V1_PREFIX}"
    return {
        "photo_url": f"{base}/public/venue-photo/{row.photo}" if row.photo else None,
        "google": not row.photo and bool(row.google_place_id) and google_maps.enabled(),
    }


def _ops_out(row: VenueBanner) -> OpsVenueOut:
    return OpsVenueOut.model_validate(row).model_copy(update=_public(row))


async def _find(db: AsyncSession, venue_id: uuid.UUID, lock: bool = False) -> VenueBanner:
    row = await db.get(VenueBanner, venue_id, with_for_update=lock)
    if row is None:
        raise NotFoundError("Không tìm thấy banner này")
    return row


async def _google(row: VenueBanner) -> VenuePhotoOut:
    if row.google_place_id and not row.photo:
        found = await google_maps.photo(row.google_place_id, row.google_photo)
        if found:
            return VenuePhotoOut(url=found.url, credit=found.credit)
    raise NotFoundError("Chưa có ảnh")


def _store(name: str, data: bytes) -> None:
    PHOTOS.mkdir(parents=True, exist_ok=True)
    (PHOTOS / name).write_bytes(data)


def _drop(name: str | None) -> None:
    if name:
        (PHOTOS / name).unlink(missing_ok=True)


@router.get("", response_model=list[VenueOut])
async def hot_venues(
    _: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> list[VenueOut]:
    """Quán nhậu hot ở trang chủ app khách, bấm vào là đặt tài xế đón tại quán."""
    rows = await db.scalars(
        select(VenueBanner)
        .where(VenueBanner.active.is_(True))
        .order_by(VenueBanner.position, VenueBanner.created_at)
        .limit(settings.VENUE_BANNERS_MAX)
    )
    return [VenueOut.model_validate(r).model_copy(update=_public(r)) for r in rows]


@router.get("/{venue_id}/photo", response_model=VenuePhotoOut)
async def hot_venue_photo(
    venue_id: uuid.UUID,
    _: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> VenuePhotoOut:
    """Ảnh quán từ Google khi GoAn chưa có ảnh riêng, kèm tên người chụp."""
    row = await _find(db, venue_id)
    if not row.active:
        raise NotFoundError("Không tìm thấy banner này")
    return await _google(row)


@public_router.get("/venue-photo/{name}")
async def venue_photo_file(
    name: str = Path(pattern=r"^[0-9a-f]{32}\.(jpg|png|webp)$"),
) -> FileResponse:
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


@ops_router.get("", response_model=OpsVenueList)
async def list_venue_banners(
    _: StaffUser = Depends(require_permission(WRITE)), db: AsyncSession = Depends(get_db)
) -> OpsVenueList:
    """Mọi banner quán, cả banner đang ẩn."""
    rows = await db.scalars(
        select(VenueBanner).order_by(VenueBanner.position, VenueBanner.created_at)
    )
    return OpsVenueList(limit=settings.VENUE_BANNERS_MAX, items=[_ops_out(r) for r in rows])


@ops_router.get("/locate", response_model=list[PlaceFound])
async def locate_venue(
    q: str = Query(min_length=2, max_length=120),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> list[PlaceFound]:
    """Tìm quán theo tên hoặc địa chỉ để điền sẵn toạ độ."""
    return [PlaceFound.model_validate(f) for f in get_index().search(q, Spot(*CENTER))]


@ops_router.post("", response_model=OpsVenueOut, status_code=status.HTTP_201_CREATED)
async def add_venue_banner(
    body: VenueIn,
    _: StaffUser = Depends(require_permission(WRITE)),
    db: AsyncSession = Depends(get_db),
) -> OpsVenueOut:
    """Thêm banner quán. Đủ số tối đa thì phải xoá bớt trước."""
    await db.execute(select(VenueBanner.id).with_for_update())
    count = await db.scalar(select(func.count()).select_from(VenueBanner)) or 0
    if count >= settings.VENUE_BANNERS_MAX:
        raise ConflictError(
            f"Tối đa {settings.VENUE_BANNERS_MAX} banner. Xoá bớt một quán rồi thêm lại"
        )
    row = VenueBanner(**body.model_dump())
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _ops_out(row)


@ops_router.put("/{venue_id}", response_model=OpsVenueOut)
async def edit_venue_banner(
    venue_id: uuid.UUID,
    body: VenueIn,
    _: StaffUser = Depends(require_permission(WRITE)),
    db: AsyncSession = Depends(get_db),
) -> OpsVenueOut:
    row = await _find(db, venue_id, lock=True)
    renamed = row.name != body.name and row.address != body.address
    if renamed or haversine_m(row.lat, row.lng, body.lat, body.lng) > SAME_PLACE_M:
        row.google_place_id = None
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return _ops_out(row)


@ops_router.delete("/{venue_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_venue_banner(
    venue_id: uuid.UUID,
    _: StaffUser = Depends(require_permission(WRITE)),
    db: AsyncSession = Depends(get_db),
) -> None:
    row = await _find(db, venue_id, lock=True)
    await db.delete(row)
    await db.commit()
    _drop(row.photo)


@ops_router.get("/{venue_id}/photo", response_model=VenuePhotoOut)
async def ops_venue_photo(
    venue_id: uuid.UUID,
    _: StaffUser = Depends(require_permission(WRITE)),
    db: AsyncSession = Depends(get_db),
) -> VenuePhotoOut:
    """Xem thử ảnh Google đang dùng cho quán."""
    return await _google(await _find(db, venue_id))


@ops_router.post("/{venue_id}/photo", response_model=OpsVenueOut)
async def upload_venue_photo(
    venue_id: uuid.UUID,
    file: UploadFile,
    _: StaffUser = Depends(require_permission(WRITE)),
    db: AsyncSession = Depends(get_db),
) -> OpsVenueOut:
    """Đổi ảnh quán. Ảnh GoAn tải lên luôn được dùng trước ảnh Google."""
    row = await _find(db, venue_id, lock=True)
    data = await file.read(PHOTO_MAX_BYTES + 1)
    if len(data) > PHOTO_MAX_BYTES:
        raise AppError("Ảnh quá 2 MB, chọn ảnh nhỏ hơn")
    ext = sniff(data)
    if ext not in PHOTO_TYPES:
        raise AppError("Chỉ nhận ảnh JPG, PNG hoặc WEBP")
    old, name = row.photo, f"{uuid.uuid4().hex}.{ext}"
    await asyncio.to_thread(_store, name, data)
    row.photo = name
    await db.commit()
    await db.refresh(row)
    _drop(old)
    return _ops_out(row)


@ops_router.delete("/{venue_id}/photo", response_model=OpsVenueOut)
async def remove_venue_photo(
    venue_id: uuid.UUID,
    _: StaffUser = Depends(require_permission(WRITE)),
    db: AsyncSession = Depends(get_db),
) -> OpsVenueOut:
    """Bỏ ảnh đã tải lên, quay về ảnh Google nếu có."""
    row = await _find(db, venue_id, lock=True)
    old, row.photo = row.photo, None
    await db.commit()
    await db.refresh(row)
    _drop(old)
    return _ops_out(row)
