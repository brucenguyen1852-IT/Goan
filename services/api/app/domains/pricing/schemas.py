from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.core.constants import TimeBand


class Coordinate(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class FareBreakdown(BaseModel):
    """Breakdown đầy đủ theo SPEC 4.4.

    Lưu ý phân bổ: `insurance_fee` và `payment_gateway_fee` được trừ TRONG phần
    `platform_commission` (nền tảng giữ), không thu thêm của rider.
    """

    base_fee: Decimal
    distance_fee: Decimal
    time_fee: Decimal
    pickup_surcharge: Decimal
    waiting_fee: Decimal = Decimal("0")
    subtotal: Decimal
    rounding: Decimal = Decimal("0")
    final_fare: Decimal
    driver_payout: Decimal
    platform_commission: Decimal
    insurance_fee: Decimal
    payment_gateway_fee: Decimal


class FareEstimateRequest(BaseModel):
    pickup: Coordinate
    dropoff: Coordinate
    requested_at: datetime | None = None
    driver_to_pickup_distance_km: Decimal | None = None


class ErrandEstimateRequest(BaseModel):
    pickup: Coordinate
    stop: Coordinate
    requested_at: datetime | None = None
    overnight: bool = False


class ErrandEstimateResponse(BaseModel):
    distance_km: Decimal
    duration_minutes: int
    breakdown: FareBreakdown
    route_polyline: str | None = None
    included_km: Decimal
    price_per_km: Decimal
    free_wait_minutes: int
    wait_fee_per_minute: Decimal
    max_wait_minutes: int
    open_hour: int
    close_hour: int
    available: bool


class HourlyPackageOut(BaseModel):
    minutes: int
    price: Decimal


class HourlyPackagesResponse(BaseModel):
    time_band: TimeBand
    packages: list[HourlyPackageOut]
    overtime_per_minute: Decimal
    overtime_max_minutes: int
    end_radius_km: Decimal
    wait_free_minutes: int
    wait_fee_per_minute: Decimal
    wait_max_minutes: int


class FareEstimateResponse(BaseModel):
    time_band: TimeBand
    distance_km: Decimal
    duration_minutes: int
    breakdown: FareBreakdown
    route_polyline: str | None = None
    fare_kind: str | None = None
