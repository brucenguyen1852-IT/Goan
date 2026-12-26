"""Tài xế tự chọn phạm vi nhận chuyến: chỉ nhận lời mời có điểm đón trong bán kính này."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError
from app.database import get_db
from app.deps import get_driver_profile
from app.domains.users.models import DriverProfile

router = APIRouter(prefix="/drivers/me", tags=["users"])


class PickupRangeIn(BaseModel):
    radius_km: int = Field(description="Một trong các mức ở `radii_km`")


class PickupRangeOut(BaseModel):
    radius_km: int
    default_km: int
    radii_km: list[int]


def _out(p: DriverProfile) -> PickupRangeOut:
    return PickupRangeOut(
        radius_km=p.pickup_radius_km or settings.PICKUP_RANGE_DEFAULT_KM,
        default_km=settings.PICKUP_RANGE_DEFAULT_KM,
        radii_km=list(settings.PICKUP_RANGE_CHOICES_KM),
    )


@router.get("/pickup-range", response_model=PickupRangeOut)
async def get_pickup_range(
    profile: DriverProfile = Depends(get_driver_profile),
) -> PickupRangeOut:
    return _out(profile)


@router.put("/pickup-range", response_model=PickupRangeOut)
async def set_pickup_range(
    payload: PickupRangeIn,
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
) -> PickupRangeOut:
    """Có hiệu lực từ đợt mời kế tiếp. Lời mời đang hiện trên màn hình vẫn nhận được."""
    if payload.radius_km not in settings.PICKUP_RANGE_CHOICES_KM:
        raise AppError("Phạm vi không hợp lệ")
    profile.pickup_radius_km = payload.radius_km
    await db.commit()
    return _out(profile)
