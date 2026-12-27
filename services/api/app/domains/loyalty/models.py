"""Đơn mua thẻ quà tặng và gói hội viên. Trả bằng chuyển khoản VietQR, tiền về thì tự phát hành."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Money, uuid_pk
from app.database import Base


class RiderOrder(Base):
    """`promotion_id` trỏ tới voucher đã phát hành: có giá trị nghĩa là đơn đã giao hàng xong."""

    __tablename__ = "rider_orders"
    __table_args__ = (Index("ix_rider_orders_user_created", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # gift_card | membership
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    code: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="pending", nullable=False)
    promotion_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("promotions.id"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
