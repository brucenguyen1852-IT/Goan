"""Tài xế: chế độ về nhà — chỉ nhận cuốc có điểm đến gần nhà, dùng giới hạn số lần mỗi ngày."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, ConflictError
from app.database import get_db
from app.deps import get_driver_profile
from app.domains.users.models import DriverProfile

router = APIRouter(prefix="/drivers/me", tags=["users"])


class HomeIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    address: str = Field(min_length=1, max_length=255)


class HomeModeIn(BaseModel):
    radius_km: int | None = Field(default=None, description="Bán kính quanh nhà; null = tắt")


class HomeModeOut(BaseModel):
    home_lat: float | None
    home_lng: float | None
    home_address: str | None
    radius_km: int | None
    uses_today: int
    uses_left: int
    radii_km: list[int]


def _today() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=7)).date().isoformat()


def _uses_today(p: DriverProfile) -> int:
    return p.home_mode_uses if p.home_mode_day == _today() else 0


def _out(p: DriverProfile) -> HomeModeOut:
    used = _uses_today(p)
    return HomeModeOut(
        home_lat=p.home_lat,
        home_lng=p.home_lng,
        home_address=p.home_address,
        radius_km=p.home_mode_radius_km,
        uses_today=used,
        uses_left=max(0, settings.HOME_MODE_USES_PER_DAY - used),
        radii_km=list(settings.HOME_MODE_RADII_KM),
    )


@router.get("/home-mode", response_model=HomeModeOut)
async def get_home_mode(profile: DriverProfile = Depends(get_driver_profile)) -> HomeModeOut:
    return _out(profile)


@router.put("/home", response_model=HomeModeOut)
async def set_home(
    payload: HomeIn,
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
) -> HomeModeOut:
    profile.home_lat, profile.home_lng, profile.home_address = (
        payload.lat,
        payload.lng,
        payload.address.strip(),
    )
    await db.commit()
    return _out(profile)


@router.post("/home-mode", response_model=HomeModeOut)
async def set_home_mode(
    payload: HomeModeIn,
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
) -> HomeModeOut:
    """Bật (có bán kính) hoặc tắt. Mỗi lần bật tính một lượt; nhận được một cuốc là tự tắt."""
    if payload.radius_km is None:
        profile.home_mode_radius_km = None
        await db.commit()
        return _out(profile)
    if payload.radius_km not in settings.HOME_MODE_RADII_KM:
        raise AppError("Bán kính không hợp lệ")
    if profile.home_lat is None or profile.home_lng is None:
        raise ConflictError("Lưu địa chỉ nhà trước khi bật chế độ về nhà")
    if profile.home_mode_radius_km:  # đang bật, chỉ đổi bán kính: không tính thêm lượt
        profile.home_mode_radius_km = payload.radius_km
        await db.commit()
        return _out(profile)
    used = _uses_today(profile)
    if used >= settings.HOME_MODE_USES_PER_DAY:
        raise ConflictError(
            f"Hôm nay đã dùng đủ {settings.HOME_MODE_USES_PER_DAY} lần chế độ về nhà"
        )
    profile.home_mode_day = _today()
    profile.home_mode_uses = used + 1
    profile.home_mode_radius_km = payload.radius_km
    await db.commit()
    return _out(profile)
