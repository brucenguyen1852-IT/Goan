import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import TimeBand
from app.core.model_base import Money, TimestampMixin, pg_enum, uuid_pk
from app.database import Base


class PricingRule(Base, TimestampMixin):
    __tablename__ = "pricing_rules"

    id: Mapped[uuid.UUID] = uuid_pk()
    time_band: Mapped[TimeBand] = mapped_column(pg_enum(TimeBand, "time_band"), nullable=False)
    base_fee: Mapped[Decimal] = mapped_column(Money, nullable=False)
    per_km: Mapped[Decimal] = mapped_column(Money, nullable=False)
    per_minute: Mapped[Decimal] = mapped_column(Money, nullable=False)
    min_fare: Mapped[Decimal] = mapped_column(Money, nullable=False)
    take_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    driver_share_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PeakPeriod(Base, TimestampMixin):
    __tablename__ = "peak_periods"
    __table_args__ = (Index("ix_peak_periods_range", "start_at", "end_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class FareTable(Base, TimestampMixin):
    __tablename__ = "fare_tables"
    __table_args__ = (Index("ix_fare_tables_kind_status", "kind", "status"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    a_km: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    a_price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    b_price_per_km: Mapped[Decimal] = mapped_column(Money, nullable=False)
    b_until_km: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    b_factor: Mapped[Decimal] = mapped_column(Numeric(5, 3), default=Decimal("1"), nullable=False)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("staff_users.id"), nullable=True
    )
    published_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("staff_users.id"), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PricingEditor(Base):
    __tablename__ = "pricing_editors"

    staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("staff_users.id"), primary_key=True
    )
    added_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("staff_users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
