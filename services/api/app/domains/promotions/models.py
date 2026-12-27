"""Khuyến mãi. Nền tảng chịu toàn bộ phần giảm: tài xế vẫn nhận đủ phần của mình trên cước gộp."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Money, uuid_pk
from app.database import Base


class Promotion(Base):
    """`kind`: public (ai cũng dùng), referral (mã giới thiệu của một khách — chủ mã KHÔNG tự dùng),
    reward (voucher riêng — CHỈ chủ voucher dùng),
    member (gói hội viên — chỉ chủ dùng, không chuyển được). Giảm theo % (có trần) hoặc số tiền cố định."""

    __tablename__ = "promotions"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), default="public", nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    percent_off: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1..100
    amount_off: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    max_discount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    min_fare: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"), nullable=False)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    per_user_limit: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    first_trip_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Hiện ở mục "Voucher hôm nay" trên trang chủ app khách (nhân viên đặt hằng ngày trên Console).
    featured: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # --- Voucher do Marketing tạo: phải được người sửa giá duyệt mới chạy ---------------
    # Mã hệ thống tự sinh (giới thiệu, thưởng) không qua duyệt nên mặc định "approved".
    approval_status: Mapped[str] = mapped_column(
        String(16), default="approved", server_default="approved", nullable=False
    )
    created_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("staff_users.id"), nullable=True
    )
    approved_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("staff_users.id"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    level: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    purpose: Mapped[str | None] = mapped_column(String(200), nullable=True)
    conditions_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Voucher giá: thay giá phần A / đơn giá phần B của Giá 1 cho chuyến dùng mã.
    a_price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    b_price_per_km: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    min_distance_km: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    transfer_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )


class VoucherTransfer(Base):
    """Lịch sử chuyển nhượng voucher riêng — để trả lời "mã này từ đâu ra" khi có khiếu nại."""

    __tablename__ = "voucher_transfers"

    id: Mapped[uuid.UUID] = uuid_pk()
    promotion_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("promotions.id"), nullable=False, index=True
    )
    from_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False, index=True
    )
    to_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PromotionRedemption(Base):
    """Một chuyến dùng tối đa một mã (UNIQUE trip_id). `reserved` lúc đặt, `applied` khi chốt
    tiền, `released` khi chuyến huỷ — mã được trả lại cho khách."""

    __tablename__ = "promotion_redemptions"

    id: Mapped[uuid.UUID] = uuid_pk()
    promotion_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("promotions.id"), nullable=False, index=True
    )
    rider_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False, index=True
    )
    trip_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("trips.id"), unique=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default="reserved", nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ReferralReward(Base):
    """Thưởng giới thiệu chi đúng một lần cho mỗi người bạn mới (UNIQUE referred_user_id)."""

    __tablename__ = "referral_rewards"
    __table_args__ = (UniqueConstraint("referred_user_id", name="uq_referral_reward_referred"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    referrer_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False, index=True
    )
    referred_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False
    )
    trip_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("trips.id"), nullable=False, index=True
    )
    reward_promotion_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("promotions.id"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
