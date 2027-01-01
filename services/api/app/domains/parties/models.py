import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, DateTime, ForeignKey, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Money, TimestampMixin, uuid_pk
from app.database import Base


def digits_of(column: Any) -> ColumnElement[str]:
    for mark in " .-+":
        column = func.replace(column, mark, "")
    return column


class Party(Base, TimestampMixin):
    __tablename__ = "parties"

    id: Mapped[uuid.UUID] = uuid_pk()
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("rider_orders.id"), unique=True, nullable=False
    )
    token: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    event_name: Mapped[str] = mapped_column(String(80), nullable=False)
    event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    guests: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cap: Mapped[Decimal] = mapped_column(Money, nullable=False)
    company_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    tax_code: Mapped[str | None] = mapped_column(String(14), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    contact: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("staff_users.id"), nullable=True
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("staff_users.id"), nullable=True
    )
