"""Một dòng cho mỗi lần thưởng đã chi. UNIQUE (tài xế, chương trình, kỳ) chặn thưởng trùng
— kể cả khi hai chuyến kết thúc cùng lúc và cùng chạm mốc."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Money, uuid_pk
from app.database import Base


class IncentiveAward(Base):
    __tablename__ = "incentive_awards"
    __table_args__ = (
        UniqueConstraint(
            "driver_id", "program_code", "period_key", name="uq_incentive_award_period"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    driver_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False, index=True
    )
    program_code: Mapped[str] = mapped_column(String(32), nullable=False)
    period_key: Mapped[str] = mapped_column(String(16), nullable=False)  # 2026-12-13 / 2026-W50
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    trip_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("trips.id"), nullable=True, index=True
    )
    wallet_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("wallet_transactions.id"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
