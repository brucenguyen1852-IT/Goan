import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import uuid_pk
from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class DriverApplication(Base):
    __tablename__ = "driver_applications"
    __table_args__ = (Index("ix_driver_applications_status", "status", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    national_id_enc: Mapped[str] = mapped_column(String(255), nullable=False)
    national_id_last4: Mapped[str] = mapped_column(String(4), nullable=False)
    date_of_birth: Mapped[str | None] = mapped_column(String(10), nullable=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(3), nullable=True)
    national_id_issued_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    license_class: Mapped[str] = mapped_column(String(10), nullable=False)
    license_number: Mapped[str] = mapped_column(String(50), nullable=False)
    license_years: Mapped[int] = mapped_column(Integer, nullable=False)
    license_issued_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    scan: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    area: Mapped[str] = mapped_column(String(80), nullable=False)
    docs: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    docs_source: Mapped[str] = mapped_column(
        String(10), default="photo", server_default="photo", nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), default="submitted", nullable=False)
    staff_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    video_room_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    video_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    video_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    video_verified_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    appointment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checklist: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    checklist_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    office_portrait: Mapped[str | None] = mapped_column(String(255), nullable=True)
    office_portrait_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    office_portrait_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    office_portrait_confirmed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    vneid_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    vneid_verified_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    license_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    activation_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False
    )


class DriverActivationCode(Base):
    __tablename__ = "driver_activation_codes"

    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("driver_applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    issued_by: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
