import uuid

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import NotFoundError
from app.database import get_db
from app.deps import get_current_driver, get_current_rider, get_redis
from app.domains.matching import service as matching_service
from app.domains.partners import service as partners_service
from app.domains.trips import repository as trips_repo
from app.domains.trips.schemas import TripOut
from app.domains.users.models import User

router = APIRouter(prefix="/matching", tags=["matching"])


class OfferPoint(BaseModel):
    lat: float | None
    lng: float | None
    address: str | None


class PendingOffer(BaseModel):
    trip_id: uuid.UUID
    pickup: OfferPoint
    dropoff: OfferPoint
    estimated_fare: str
    expires_in_sec: int
    vehicle_model: str | None = None
    vehicle_gearbox: str | None = None
    driver_payout: str | None = None
    service: str = "ride"
    errand_type: str | None = None
    pay_with: str = "cash"
    errand_note: str | None = None
    errand_overnight: bool = False
    hire_minutes: int | None = None
    scheduled_at: str | None = None
    stop: OfferPoint | None = None
    after_current: bool = False


@router.get("/offers", response_model=list[PendingOffer])
async def pending_offers(
    chain: bool = Query(False, description="App nhận được chuyến nối tiếp khi đang chạy chuyến"),
    hourly: bool = Query(False, description="App chạy được chuyến thuê theo giờ và sạc qua đêm"),
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> list[PendingOffer]:
    """Lời mời đang chờ tài xế này (fallback HTTP khi WebSocket không tới được).

    `chain=true` báo máy chủ rằng app này biết hiện chuyến nối tiếp, nên tài xế sắp trả khách mới
    được mời. App cũ không gửi thì không bao giờ bị mời giữa chuyến. `hourly=true` cũng vậy với
    chuyến thuê theo giờ và sạc qua đêm: app không gửi thì không được mời, không được gán."""
    from sqlalchemy import select

    from app.core.constants import OnlineStatus, TripStatus
    from app.domains.trips.models import Trip
    from app.domains.users import repository as users_repo
    from app.redis_client import DRIVER_CHAIN_READY_KEY, TRIP_DECLINED_KEY, TRIP_OFFER_KEY

    await matching_service.declare_hourly(redis, driver.id, hourly)
    profile = await users_repo.get_driver_profile_by_user(db, driver.id)
    if profile is None or profile.online_status is OnlineStatus.OFFLINE:
        return []
    on_trip = profile.online_status is OnlineStatus.ON_TRIP
    if on_trip:
        if not chain or not settings.CHAIN_ENABLED:
            return []
        key = DRIVER_CHAIN_READY_KEY.format(driver_id=driver.id)
        await redis.set(key, "1", ex=settings.CHAIN_READY_SECONDS)
    searching = list(await db.scalars(select(Trip.id).where(Trip.status == TripStatus.MATCHING)))
    if not searching:
        return []
    pipe = redis.pipeline(transaction=False)
    for trip_id in searching:
        pipe.sismember(TRIP_OFFER_KEY.format(trip_id=trip_id), str(driver.id))
        pipe.sismember(TRIP_DECLINED_KEY.format(trip_id=trip_id), str(driver.id))
    flags = await pipe.execute()
    mine = [
        trip_id
        for trip_id, invited, declined in zip(searching, flags[::2], flags[1::2], strict=True)
        if invited and not declined
    ]
    if not mine:
        return []
    out: list[PendingOffer] = []
    for t in await db.scalars(
        select(Trip).where(Trip.id.in_(mine), Trip.status == TripStatus.MATCHING)
    ):
        if matching_service.needs_new_app(t) and not hourly:
            continue
        if on_trip and not await matching_service.chain_base(db, redis, profile, t):
            continue
        out.append(
            PendingOffer(
                trip_id=t.id,
                pickup=OfferPoint(lat=t.pickup_lat, lng=t.pickup_lng, address=t.pickup_address),
                dropoff=OfferPoint(lat=t.dropoff_lat, lng=t.dropoff_lng, address=t.dropoff_address),
                estimated_fare=str(t.estimated_fare or 0),
                expires_in_sec=settings.MATCHING_OFFER_TTL_SECONDS,
                vehicle_model=t.vehicle_model,
                vehicle_gearbox=t.vehicle_gearbox,
                after_current=on_trip,
                **matching_service.offer_details(t),
            )
        )
    return out


class MapSpot(BaseModel):
    lat: float
    lng: float


class DriversAround(BaseModel):
    radius_km: int
    count: int
    spots: list[MapSpot]


@router.get("/around", response_model=DriversAround)
async def drivers_around(
    lat: float = Query(ge=-90, le=90),
    lng: float = Query(ge=-180, le=180),
    _: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> DriversAround:
    """Bản đồ "Tài xế quanh đây" của khách. Vị trí là gần đúng, không kèm danh tính."""
    count, spots = await matching_service.drivers_on_map(db, redis, lat=lat, lng=lng)
    return DriversAround(
        radius_km=settings.DRIVER_MAP_RADIUS_KM,
        count=count,
        spots=[MapSpot(lat=a, lng=b) for a, b in spots],
    )


class HeatmapZone(BaseModel):
    id: uuid.UUID
    name: str
    lat: float
    lng: float
    radius_m: int
    is_new_zone: bool
    active_hours: dict


@router.post("/trips/{trip_id}/accept", response_model=TripOut)
async def accept_trip(
    trip_id: uuid.UUID,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TripOut:
    """Tài xế nhận chuyến (fallback HTTP của event WS `trip_offer_response`)."""
    trip = await trips_repo.get_trip(db, trip_id)
    if trip is None:
        raise NotFoundError("Không tìm thấy chuyến")
    trip = await matching_service.accept_offer(db, redis, trip, driver.id)
    return TripOut.model_validate(trip)


@router.post("/trips/{trip_id}/decline", status_code=status.HTTP_204_NO_CONTENT)
async def decline_trip(
    trip_id: uuid.UUID,
    driver: User = Depends(get_current_driver),
    redis: Redis = Depends(get_redis),
) -> None:
    """Tài xế bấm bỏ qua: không mời lại chuyến này, và mời người kế tiếp sớm hơn."""
    await matching_service.decline_offer(redis, trip_id, driver.id)


@router.get("/heatmap", response_model=list[HeatmapZone])
async def satellite_heatmap(
    _: User = Depends(get_current_driver), db: AsyncSession = Depends(get_db)
) -> list[HeatmapZone]:
    """Gợi ý vị trí trực vệ tinh cho driver app (SPEC 6.4a)."""
    zones = await partners_service.list_satellite_zones(db)
    return [
        HeatmapZone(
            id=z.id,
            name=z.name,
            lat=z.lat,
            lng=z.lng,
            radius_m=z.radius_m,
            is_new_zone=z.is_new_zone,
            active_hours=z.active_hours or {},
        )
        for z in zones
    ]
