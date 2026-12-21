from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.domains.pricing import service as pricing_service
from app.domains.pricing.schemas import FareEstimateRequest, FareEstimateResponse

router = APIRouter(prefix="/pricing", tags=["pricing"])


@router.post("/estimate", response_model=FareEstimateResponse)
async def estimate_fare(
    payload: FareEstimateRequest, db: AsyncSession = Depends(get_db)
) -> FareEstimateResponse:
    """Trả giá ước tính TRƯỚC khi rider xác nhận đặt (SPEC 4.5)."""
    requested_at = payload.requested_at or datetime.now(timezone.utc)
    time_band = await pricing_service.resolve_time_band_db(db, requested_at)
    rule = await pricing_service.get_fare_rule(db, time_band, at=requested_at)
    # Cùng một nguồn đường đi với lúc tạo chuyến, để giá ước tính khớp giá lúc đặt.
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
