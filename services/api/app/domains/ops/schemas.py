import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import DriverApprovalStatus, OnlineStatus, TripStatus, UserStatus
from app.domains.trips.schemas import HireOut


class FleetTripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: TripStatus
    service: str
    rider_name_masked: str | None = None
    pickup_address: str | None
    pickup_lat: float
    pickup_lng: float
    stop_address: str | None
    stop_lat: float | None
    stop_lng: float | None
    dropoff_address: str | None
    dropoff_lat: float | None
    dropoff_lng: float | None
    distance_km: Decimal | None
    matched_at: datetime | None
    driver_arrived_at: datetime | None
    started_at: datetime | None
    errand_overnight: bool = False
    hire: HireOut | None = None
    parked: bool = Field(
        default=False,
        description="Xe đang đỗ chờ khách hoặc chờ xong việc, app ít gửi vị trí nên đừng báo mất tín hiệu",
    )


class FleetWaitingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rider_name_masked: str | None = None
    pickup_address: str | None
    pickup_lat: float
    pickup_lng: float
    requested_at: datetime | None
    hire_minutes: int | None = None


class FleetDriverOut(BaseModel):
    """Một chấm trên bản đồ Live Ops. Không kèm PII: bản đồ không cần số điện thoại."""

    driver_id: uuid.UUID
    full_name_masked: str | None
    online_status: OnlineStatus
    lat: float | None
    lng: float | None
    rating_avg: Decimal
    total_trips: int
    current_trip_id: uuid.UUID | None = None
    signal_at: datetime | None = None
    position_at: datetime | None = None
    trip: FleetTripOut | None = None


class FleetSnapshot(BaseModel):
    taken_at: datetime
    drivers_online: int
    drivers_on_trip: int
    trips_active: int
    drivers: list[FleetDriverOut]
    waiting: list[FleetWaitingOut]
    signal_lost_after: int


class FleetPoint(BaseModel):
    lat: float
    lng: float
    at: datetime


class FleetTrack(BaseModel):
    trail: list[FleetPoint]
    route: list[tuple[float, float]]
    target: Literal["pickup", "stop", "dropoff"] | None = None
    remaining_km: Decimal | None = None
    eta_minutes: int | None = None


class OpsDriverOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    driver_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    phone_masked: str | None
    national_id_masked: str | None
    national_id_verified: bool
    license_number: str
    approval_status: DriverApprovalStatus
    approval_note: str | None = None
    approved_at: datetime | None = None
    account_status: UserStatus
    online_status: OnlineStatus
    rating_avg: Decimal
    total_trips: int
    fraud_strikes: int
    escrow_balance: Decimal


class DecisionRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=500, description="Lý do, gửi kèm cho tài xế")


class ApproveRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class OpsTripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: TripStatus
    rider_id: uuid.UUID
    driver_id: uuid.UUID | None = None
    pickup_address: str | None = None
    dropoff_address: str | None = None
    distance_km: Decimal | None = None
    estimated_fare: Decimal | None = None
    final_fare: Decimal | None = None
    driver_payout: Decimal | None = None
    requested_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    pickup_lat: float | None = None
    pickup_lng: float | None = None
    dropoff_lat: float | None = None
    dropoff_lng: float | None = None
    vehicle_model: str | None = None
    vehicle_plate: str | None = None
    service: str = "ride"
    errand_type: str | None = None
    errand_note: str | None = None
    errand_overnight: bool = False
    prepaid_at: datetime | None = None
    hire: HireOut | None = None
    waiting_fee: Decimal = Decimal("0")
    stop_address: str | None = None
    rider_name: str | None = None
    rider_phone_masked: str | None = None
    driver_name: str | None = None
    driver_phone_masked: str | None = None


class OpsNearbyDriver(BaseModel):
    driver_id: uuid.UUID
    name: str | None
    phone_masked: str | None
    distance_km: Decimal
    old_app: bool = Field(
        default=False, description="App bản cũ, không chạy được chuyến này nên không gán được"
    )


class OpsTripReason(BaseModel):
    reason: str = Field(min_length=5, max_length=300)


class OpsAssignRequest(OpsTripReason):
    driver_id: uuid.UUID


class OpsTripPage(BaseModel):
    items: list[OpsTripOut]
    next_cursor: str | None = None


class GpsPointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    lat: float
    lng: float
    recorded_at: datetime
