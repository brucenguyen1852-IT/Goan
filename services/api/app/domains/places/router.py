import uuid
from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import ConflictError, NotFoundError
from app.database import get_db
from app.deps import get_current_rider
from app.domains.places.models import SavedPlace
from app.domains.users.models import User

router = APIRouter(prefix="/places", tags=["places"])

Kind = Literal["home", "work", "other"]
PlaceIcon = Literal[
    "map-pin",
    "heart",
    "star-solid",
    "home",
    "apartment",
    "users",
    "briefcase",
    "school",
    "hospital",
    "gym",
    "food",
    "coffee",
    "cart",
    "car",
    "plane",
]


class PlaceEdit(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=60)
    address: str = Field(min_length=1, max_length=255)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    icon: PlaceIcon | None = None


class PlaceIn(PlaceEdit):
    kind: Kind = "other"


class PlaceOut(PlaceIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


async def _mine(db: AsyncSession, user_id: uuid.UUID) -> list[SavedPlace]:
    rows = await db.scalars(
        select(SavedPlace).where(SavedPlace.user_id == user_id).order_by(SavedPlace.created_at)
    )
    order = {"home": 0, "work": 1, "other": 2}
    return sorted(rows, key=lambda p: order.get(p.kind, 3))


@router.get("", response_model=list[PlaceOut])
async def list_places(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> list[PlaceOut]:
    return [PlaceOut.model_validate(p) for p in await _mine(db, rider.id)]


@router.post("", response_model=PlaceOut, status_code=status.HTTP_201_CREATED)
async def save_place(
    payload: PlaceIn, rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> PlaceOut:
    """Lưu địa chỉ quen. Nhà và Công ty mỗi loại một chỗ: lưu lại thì thay chỗ cũ."""
    places = await _mine(db, rider.id)
    if payload.kind in ("home", "work"):
        existing = next((p for p in places if p.kind == payload.kind), None)
        if existing is not None:
            for k, v in payload.model_dump(exclude_unset=True).items():
                setattr(existing, k, v)
            await db.commit()
            return PlaceOut.model_validate(existing)
    if len(places) >= settings.SAVED_PLACES_MAX:
        raise ConflictError(f"Lưu tối đa {settings.SAVED_PLACES_MAX} địa chỉ. Xoá bớt rồi lưu lại")
    place = SavedPlace(user_id=rider.id, **payload.model_dump())
    db.add(place)
    await db.commit()
    await db.refresh(place)
    return PlaceOut.model_validate(place)


async def _own(db: AsyncSession, place_id: uuid.UUID, user_id: uuid.UUID) -> SavedPlace:
    place = await db.get(SavedPlace, place_id)
    if place is None or place.user_id != user_id:
        raise NotFoundError("Không tìm thấy địa chỉ")
    return place


@router.put("/{place_id}", response_model=PlaceOut)
async def edit_place(
    place_id: uuid.UUID,
    payload: PlaceEdit,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> PlaceOut:
    """Sửa tên, vị trí hoặc biểu tượng của địa chỉ đã lưu. Bỏ trống icon thì giữ icon cũ."""
    place = await _own(db, place_id, rider.id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(place, k, v)
    await db.commit()
    return PlaceOut.model_validate(place)


@router.delete("/{place_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_place(
    place_id: uuid.UUID,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> None:
    await db.delete(await _own(db, place_id, rider.id))
    await db.commit()
