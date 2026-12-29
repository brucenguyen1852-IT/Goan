from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import TimeBand
from app.core.middleware import signed_in
from app.database import get_db
from app.domains.pricing import service as pricing_service
from app.domains.pricing.schemas import (
    ErrandEstimateRequest,
    ErrandEstimateResponse,
    FareEstimateRequest,
    FareEstimateResponse,
)
from app.integrations import google_maps

router = APIRouter(prefix="/pricing", tags=["pricing"])


async def mark_guest(request: Request) -> None:
    google_maps.guest.set(not signed_in(request))


@router.post("/estimate", response_model=FareEstimateResponse, dependencies=[Depends(mark_guest)])
async def estimate_fare(
    payload: FareEstimateRequest, db: AsyncSession = Depends(get_db)
) -> FareEstimateResponse:
    """Trả giá ước tính TRƯỚC khi rider xác nhận đặt (SPEC 4.5)."""
    requested_at = payload.requested_at or datetime.now(timezone.utc)
    time_band = await pricing_service.resolve_time_band_db(db, requested_at)
    rule = await pricing_service.get_fare_rule(db, time_band, at=requested_at)
    from app.integrations.maps import get_maps_provider

    route = await get_maps_provider().get_route(
        payload.pickup.lat, payload.pickup.lng, payload.dropoff.lat, payload.dropoff.lng
    )
    distance_km, duration_minutes = route.distance_km, route.duration_minutes
    breakdown = pricing_service.calculate_fare(
        distance_km=distance_km,
        duration_minutes=duration_minutes,
        time_band=time_band,
        driver_to_pickup_distance_km=payload.driver_to_pickup_distance_km,
        rule=rule,
    )
    return FareEstimateResponse(
        time_band=time_band,
        distance_km=distance_km,
        duration_minutes=duration_minutes,
        breakdown=breakdown,
        route_polyline=route.polyline,
        fare_kind=rule.table_kind,
    )


@router.post(
    "/errand-estimate", response_model=ErrandEstimateResponse, dependencies=[Depends(mark_guest)]
)
async def estimate_errand(payload: ErrandEstimateRequest) -> ErrandEstimateResponse:
    """Giá trọn gói đưa xe đi việc, báo trước khi khách đặt. Ngoài giờ vẫn báo giá để khách hẹn."""
    from app.domains.trips import errands

    route = await errands.plan_route(
        payload.pickup.lat, payload.pickup.lng, payload.stop.lat, payload.stop.lng
    )
    hour = pricing_service.local_hour(payload.requested_at or datetime.now(timezone.utc))
    return ErrandEstimateResponse(
        distance_km=route.distance_km,
        duration_minutes=route.duration_minutes,
        route_polyline=route.polyline,
        breakdown=pricing_service.calculate_fare(
            distance_km=route.distance_km,
            duration_minutes=route.duration_minutes,
            time_band=TimeBand.NORMAL,
            rule=errands.current_rule(),
        ),
        included_km=settings.ERRAND_INCLUDED_KM,
        price_per_km=settings.ERRAND_PRICE_PER_KM,
        free_wait_minutes=settings.ERRAND_FREE_WAIT_MINUTES,
        wait_fee_per_minute=settings.ERRAND_WAIT_FEE_PER_MINUTE,
        max_wait_minutes=settings.ERRAND_WAIT_MAX_BILLABLE_MINUTES,
        open_hour=settings.ERRAND_START_HOUR,
        close_hour=settings.ERRAND_END_HOUR,
        available=settings.ERRAND_START_HOUR <= hour < settings.ERRAND_END_HOUR,
    )
