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
    waiting_fee: Decimal = Decimal("0")  # phí chờ tại điểm đón, 100% về tài xế
    subtotal: Decimal
    rounding: Decimal = Decimal("0")  # phần lẻ thêm hoặc bớt để tròn nghìn, có thể âm
    final_fare: Decimal  # sau khi áp cước tối thiểu và làm tròn
    driver_payout: Decimal  # phần của tài xế + 100% phụ thu đón xa và phí chờ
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
    requested_at: datetime | None = None  # giờ hẹn; để trống = đi ngay


class ErrandEstimateResponse(BaseModel):
    distance_km: Decimal  # cả đi lẫn về
    duration_minutes: int  # chỉ tính lúc lái, chưa gồm chờ
    breakdown: FareBreakdown
    route_polyline: str | None = None
    included_km: Decimal
    price_per_km: Decimal
    free_wait_minutes: int
    wait_fee_per_minute: Decimal
    max_wait_minutes: int
    open_hour: int
    close_hour: int
    available: bool  # giờ chọn có nằm trong khung phục vụ không


class FareEstimateResponse(BaseModel):
    time_band: TimeBand
    distance_km: Decimal
    duration_minutes: int
    breakdown: FareBreakdown
    route_polyline: str | None = None  # "lat,lng;lat,lng;…" theo đường bộ để app vẽ
    # "promo" = đang chạy Giá 1 (được áp voucher), "standard" = Giá 2, None = biểu giá cũ.
    fare_kind: str | None = None
