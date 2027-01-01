from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Request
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
    HourlyPackageOut,
    HourlyPackagesResponse,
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

    tariff = errands.current_tariff(payload.overnight)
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
            rule=pricing_service.errand_rule(tariff),
        ),
        included_km=tariff["a_km"],
        price_per_km=tariff["b_price_per_km"],
        free_wait_minutes=tariff["free_minutes"],
        wait_fee_per_minute=tariff["fee_per_minute"],
        max_wait_minutes=tariff["max_minutes"],
        open_hour=settings.OVERNIGHT_START_HOUR
        if payload.overnight
        else settings.ERRAND_START_HOUR,
        close_hour=settings.OVERNIGHT_END_HOUR if payload.overnight else settings.ERRAND_END_HOUR,
        available=errands.is_open(hour, payload.overnight),
    )


@router.get("/hourly", response_model=HourlyPackagesResponse)
async def hourly_packages(
    at: datetime | None = Query(None, description="Giờ bắt đầu thuê, bỏ trống là bây giờ"),
    db: AsyncSession = Depends(get_db),
) -> HourlyPackagesResponse:
    """Bốn gói thuê tài xế theo giờ, giá cuối cùng cho giờ bắt đầu đã chọn."""
    from app.domains.trips import hourly

    band = await pricing_service.resolve_time_band_db(db, at or datetime.now(timezone.utc))
    tariffs = [hourly.tariff_for(minutes, band) for minutes in settings.HOURLY_PACKAGES]
    return HourlyPackagesResponse(
        time_band=band,
        packages=[HourlyPackageOut(minutes=t["minutes"], price=t["price"]) for t in tariffs],
        overtime_per_minute=tariffs[0]["overtime_per_minute"],
        overtime_max_minutes=settings.HOURLY_OVERTIME_MAX_MINUTES,
        end_radius_km=settings.HOURLY_END_RADIUS_KM,
        wait_free_minutes=settings.WAIT_FREE_MINUTES,
        wait_fee_per_minute=settings.WAIT_FEE_PER_MINUTE,
        wait_max_minutes=settings.WAIT_MAX_BILLABLE_MINUTES,
    )
