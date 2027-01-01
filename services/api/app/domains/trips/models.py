import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Uuid,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.config import settings
from app.core.constants import TimeBand, TripActorType, TripEventType, TripStatus
from app.core.model_base import Money, TimestampMixin, pg_enum, uuid_pk
from app.core.money import vnd
from app.database import Base


class Trip(Base, TimestampMixin):
    __tablename__ = "trips"
    __table_args__ = (
        Index("ix_trips_status_requested_at", "status", "requested_at"),
        Index("ix_trips_driver_id", "driver_id"),
        Index("ix_trips_rider_id", "rider_id"),
        Index("ix_trips_share_token", "share_token", unique=True),
        Index("ix_trips_scheduled", "status", "scheduled_at"),
        Index("ix_trips_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    rider_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    driver_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)
    status: Mapped[TripStatus] = mapped_column(
        pg_enum(TripStatus, "trip_status"), default=TripStatus.REQUESTED, nullable=False
    )

    pickup_lat: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_lng: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dropoff_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    dropoff_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    dropoff_address: Mapped[str | None] = mapped_column(String(255), nullable=True)

    driver_to_pickup_distance_km: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    route_polyline: Mapped[str | None] = mapped_column(Text, nullable=True)
    optimal_distance_km: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)

    time_band: Mapped[TimeBand] = mapped_column(
        pg_enum(TimeBand, "time_band"), default=TimeBand.NORMAL, nullable=False
    )

    fare_table_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("fare_tables.id"), nullable=True, index=True
    )
    estimated_fare: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    final_fare: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    distance_km: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pickup_surcharge: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"), nullable=False)
    platform_commission: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    driver_payout: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    insurance_fee: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    cancellation_fee: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"), nullable=False)
    promo_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    discount_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"), nullable=False)

    pickup_surcharge_subsidized: Mapped[Decimal] = mapped_column(
        Money, default=Decimal("0"), nullable=False
    )

    qr_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    driver_arrived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    restaurant_partner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("partners.id"), nullable=True, index=True
    )
    preferred_driver_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    after_trip_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    insurance_voided: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    passenger_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    passenger_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    passenger_pin: Mapped[str | None] = mapped_column(String(8), nullable=True)
    passenger_pin_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    vehicle_model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    vehicle_plate: Mapped[str | None] = mapped_column(String(20), nullable=True)
    vehicle_gearbox: Mapped[str | None] = mapped_column(String(10), nullable=True)

    waiting_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    waiting_fee: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"), nullable=False)

    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    pay_with: Mapped[str] = mapped_column(
        String(16), default="cash", server_default="cash", nullable=False
    )
    service: Mapped[str] = mapped_column(
        String(16), default="ride", server_default="ride", nullable=False
    )
    errand_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    errand_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    errand_tariff: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    stop_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    stop_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    stop_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    errand_arrived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    errand_left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    errand_wait_minutes: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    errand_wait_fee: Mapped[Decimal] = mapped_column(
        Money, default=Decimal("0"), server_default="0", nullable=False
    )

    errand_overnight: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    key_spot: Mapped[str | None] = mapped_column(String(200), nullable=True)
    prepaid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hourly_tariff: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    hire_notice: Mapped[int] = mapped_column(
        SmallInteger, default=0, server_default="0", nullable=False
    )

    driver_share_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    settlement: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    share_token: Mapped[str | None] = mapped_column(String(40), nullable=True)

    idempotency_key: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)

    @property
    def queued(self) -> bool:
        return self.after_trip_id is not None and self.status is TripStatus.DRIVER_ARRIVING

    @property
    def must_prepay(self) -> bool:
        return (
            self.errand_overnight
            and self.prepaid_at is None
            and settings.PAYMENT_MODE == "cash_to_driver"
        )

    @property
    def amount_due(self) -> Decimal | None:
        if self.status is TripStatus.DRIVER_ARRIVING:
            met = self.driver_arrived_at is not None and not self.queued
            return vnd(self.estimated_fare or 0) if met and self.must_prepay else None
        if self.settlement is None or self.status is not TripStatus.IN_PROGRESS:
            return None
        return Decimal(self.settlement["amount"])

    @property
    def due_discount(self) -> Decimal | None:
        if self.settlement is None or self.status is not TripStatus.IN_PROGRESS:
            return None
        return Decimal(self.settlement.get("discount") or 0)

    @property
    def hire(self) -> dict | None:
        from app.domains.trips import hourly

        return hourly.clock(self)

    @property
    def hire_minutes(self) -> int | None:
        return int(self.hourly_tariff["minutes"]) if self.hourly_tariff else None


class TripGpsLog(Base):
    __tablename__ = "trip_gps_logs"
    __table_args__ = (Index("ix_trip_gps_logs_trip_recorded", "trip_id", "recorded_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    trip_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False
    )
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TripEvent(Base):
    __tablename__ = "trip_events"
    __table_args__ = (Index("ix_trip_events_trip_created", "trip_id", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    trip_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[TripEventType] = mapped_column(
        pg_enum(TripEventType, "trip_event_type"), nullable=False
    )
    from_status: Mapped[TripStatus | None] = mapped_column(
        pg_enum(TripStatus, "trip_status"), nullable=True
    )
    to_status: Mapped[TripStatus | None] = mapped_column(
        pg_enum(TripStatus, "trip_status"), nullable=True
    )
    actor_type: Mapped[TripActorType] = mapped_column(
        pg_enum(TripActorType, "trip_actor_type"), default=TripActorType.SYSTEM, nullable=False
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class TripRating(Base):
    __tablename__ = "trip_ratings"
    __table_args__ = (Index("ix_trip_ratings_driver", "driver_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    trip_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("trips.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    rider_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False, index=True
    )
    driver_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    stars: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
