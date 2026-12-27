"""An toàn chuyến đi: biên bản giao/nhận xe và cảnh báo SOS.

Lái hộ khác gọi xe ở một điểm: tài xế cầm lái XE CỦA KHÁCH. Tranh chấp hay gặp nhất là
"xe bị trầy sau chuyến" — không có ảnh lúc nhận xe thì không ai chứng minh được gì. Vì vậy
mỗi chuyến có hai biên bản: lúc nhận xe (trước khi bắt đầu) và lúc trả xe (trước khi kết thúc).
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import uuid_pk
from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TripHandover(Base):
    __tablename__ = "trip_handovers"
    __table_args__ = (UniqueConstraint("trip_id", "phase", name="uq_trip_handover_phase"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    trip_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False
    )
    phase: Mapped[str] = mapped_column(String(10), nullable=False)  # pickup | dropoff
    photo_keys: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fuel_level: Mapped[str | None] = mapped_column(String(10), nullable=True)
    belongings: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    # Phản hồi của khách: pending | confirmed | disputed
    rider_status: Mapped[str] = mapped_column(String(12), default="pending", nullable=False)
    rider_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    rider_responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)


class SafetyAlert(Base):
    """Một lần bấm SOS. Console thấy ngay, người trực xác nhận đã nhận và đóng khi xong."""

    __tablename__ = "safety_alerts"
    __table_args__ = (Index("ix_safety_alerts_status_created", "status", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    trip_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("trips.id", ondelete="SET NULL"), nullable=True, index=True
    )
    raised_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False, index=True
    )
    raised_by_role: Mapped[str] = mapped_column(String(10), nullable=False)  # rider | driver
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    emergency_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # open | acknowledged | resolved
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    handled_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)  # staff_users.id
    handled_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
