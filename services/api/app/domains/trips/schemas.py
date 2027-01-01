import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import TimeBand, TripActorType, TripEventType, TripStatus
from app.domains.pricing.schemas import Coordinate, FareBreakdown


class VehicleIn(BaseModel):
    model: str = Field(min_length=2, max_length=60)
    plate: str = Field(min_length=4, max_length=20)
    gearbox: Literal["auto", "manual"] = "auto"


class ErrandIn(BaseModel):
    """Đưa xe đi việc: nhận xe ở điểm đón, tới `stop`, chờ xong rồi trả xe về điểm đón."""

    type: Literal["inspection", "maintenance", "wash", "charging"]
    stop: Coordinate
    stop_address: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=300)
    overnight: bool = Field(default=False, description="Sạc qua đêm, chỉ cho `charging`")
    key_spot: str | None = Field(
        default=None,
        max_length=200,
        description="Chỗ để chìa khoá khi trả xe, bắt buộc nếu qua đêm",
    )


class HourlyIn(BaseModel):
    """Thuê tài xế theo giờ. Nơi kết thúc là `dropoff`, gửi trùng `pickup` là quay về chỗ đón."""

    minutes: int = Field(description="Một trong các gói ở `/pricing/hourly`", examples=[240])
    note: str | None = Field(default=None, max_length=300)


class TripCreate(BaseModel):
    pickup: Coordinate
    pickup_address: str | None = None
    dropoff: Coordinate
    dropoff_address: str | None = None
    restaurant_partner_qr_token: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=64)
    promo_code: str | None = Field(default=None, max_length=32)
    passenger_name: str | None = Field(default=None, max_length=80)
    passenger_phone: str | None = Field(default=None, max_length=20)
    scheduled_at: datetime | None = None
    vehicle: VehicleIn | None = None
    errand: ErrandIn | None = None
    hourly: HourlyIn | None = None
    pay_with: Literal["cash", "transfer"] = "cash"

    rebook_trip_id: uuid.UUID | None = None

    @field_validator("passenger_phone")
    @classmethod
    def _chuan_hoa_so(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        from app.core.phone import InvalidPhoneError, normalize_phone

        try:
            return normalize_phone(v)
        except InvalidPhoneError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("passenger_name")
    @classmethod
    def _ten(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return v or None


class HireOut(BaseModel):
    """Đồng hồ của chuyến thuê theo giờ, tính theo giờ máy chủ lúc trả lời."""

    minutes: int
    price: Decimal
    overtime_per_minute: Decimal
    overtime_max_minutes: int
    running: bool
    elapsed_seconds: int
    overtime_minutes: int
    overtime_fee: Decimal
    round_to: Decimal


class TripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rider_id: uuid.UUID
    driver_id: uuid.UUID | None
    status: TripStatus
    time_band: TimeBand
    pickup_lat: float
    pickup_lng: float
    pickup_address: str | None
    dropoff_lat: float | None
    dropoff_lng: float | None
    dropoff_address: str | None
    estimated_fare: Decimal | None
    final_fare: Decimal | None
    distance_km: Decimal | None
    optimal_distance_km: Decimal | None
    route_polyline: str | None = None
    promo_code: str | None = None
    discount_amount: Decimal = Decimal("0")
    duration_minutes: int | None
    pickup_surcharge: Decimal
    platform_commission: Decimal | None
    driver_payout: Decimal | None
    insurance_fee: Decimal | None
    insurance_voided: bool
    cancellation_fee: Decimal
    qr_verified_at: datetime | None
    driver_arrived_at: datetime | None
    rated_at: datetime | None
    requested_at: datetime | None
    matched_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    cancellation_reason: str | None
    passenger_name: str | None = None
    passenger_phone: str | None = None
    waiting_minutes: int = 0
    waiting_fee: Decimal = Decimal("0")
    scheduled_at: datetime | None = None
    vehicle_model: str | None = None
    vehicle_plate: str | None = None
    vehicle_gearbox: str | None = None
    pay_with: str = "cash"
    service: str = "ride"
    errand_type: str | None = None
    errand_note: str | None = None
    stop_lat: float | None = None
    stop_lng: float | None = None
    stop_address: str | None = None
    errand_arrived_at: datetime | None = None
    errand_left_at: datetime | None = None
    errand_wait_minutes: int = 0
    errand_wait_fee: Decimal = Decimal("0")
    errand_tariff: dict | None = None
    errand_overnight: bool = False
    key_spot: str | None = None
    prepaid_at: datetime | None = None
    hire: HireOut | None = None
    amount_due: Decimal | None = None
    due_discount: Decimal | None = None
    queued: bool = False


class TripContactOut(BaseModel):
    """Thẻ người ở đầu bên kia của chuyến."""

    name: str | None
    phone: str | None
    rating_avg: Decimal | None = None
    rating_count: int = 0
    total_trips: int = 0
    years_experience: int | None = None
    photo_url: str | None = None
    can_call_in_app: bool = False


class TripCreateResponse(BaseModel):
    trip: TripOut
    estimate: FareBreakdown


class VerifyQrRequest(BaseModel):
    qr_token: str = Field(min_length=8, max_length=128)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class VerifyPinRequest(BaseModel):
    """Tài xế nhập mã PIN người đi đọc cho (chuyến đặt hộ)."""

    pin: str = Field(min_length=4, max_length=8)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class PassengerOut(BaseModel):
    """Thông tin người đi — chỉ người đặt chuyến xem được (có mã PIN)."""

    passenger_name: str | None
    passenger_phone: str | None
    pin: str | None


class MeetCodeOut(BaseModel):
    """Mã QR tài xế đưa cho khách quét ở điểm đón."""

    qr_token: str


class CompleteTripRequest(BaseModel):
    lat: float | None = None
    lng: float | None = None
    far_reason: str | None = Field(default=None, max_length=200)
    idempotency_key: str | None = Field(default=None, max_length=64)


class PaymentDueRequest(BaseModel):
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    far_reason: str | None = Field(default=None, max_length=200)


class CompleteTripResponse(BaseModel):
    trip: TripOut
    fare: FareBreakdown
    driver_actual_payout: Decimal
    escrow_deducted: Decimal
    route_deviation_detected: bool


class CancelTripRequest(BaseModel):
    reason: str | None = None


class PrivateDealReport(BaseModel):
    note: str | None = Field(default=None, max_length=300)


class GpsPing(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    recorded_at: datetime | None = None
    sent_at: datetime | None = Field(
        default=None, description="Giờ trên máy lúc gửi, để bù khi đồng hồ máy chạy lệch"
    )


class GpsPointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    lat: float
    lng: float
    recorded_at: datetime


class ArrivedRequest(BaseModel):
    """Tài xế báo đã tới điểm đón. Toạ độ để đối chiếu — báo đến từ xa 5km là dấu hiệu bất thường."""

    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class RateTripRequest(BaseModel):
    stars: int = Field(ge=1, le=5, description="1 đến 5 sao", examples=[5])
    comment: str | None = Field(default=None, max_length=500)


class TripRatingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trip_id: uuid.UUID
    driver_id: uuid.UUID
    stars: int
    comment: str | None
    created_at: datetime


class RateTripResponse(BaseModel):
    rating: TripRatingOut
    driver_rating_avg: Decimal
    driver_total_ratings: int


class TripEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_type: TripEventType
    from_status: TripStatus | None
    to_status: TripStatus | None
    actor_type: TripActorType
    payload: dict
    created_at: datetime


class AssignDriverRequest(BaseModel):
    """Điều phối viên gán tài xế thủ công khi matching tự động không ra kết quả."""

    driver_id: uuid.UUID
    reason: str = Field(
        min_length=3, max_length=255, examples=["Khách gọi tổng đài, khu vực thưa tài xế"]
    )


class LiveActivityRequest(BaseModel):
    token: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{32,400}$")
