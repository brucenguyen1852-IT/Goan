"""pricing_rules + peak_periods (SPEC 4.1), bảng giá hai phần và danh sách người được sửa giá."""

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
    """Khung giờ cao điểm đặc biệt (giao thừa, lễ Tết...) — service kiểm tra overlap."""

    __tablename__ = "peak_periods"
    __table_args__ = (Index("ix_peak_periods_range", "start_at", "end_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class FareTable(Base, TimestampMixin):
    """Bảng giá hai phần (bảng giá mới, thay biểu giá phí nền + km + phút khi đã xuất bản).

    - Phần A: `a_km` km đầu tính trọn gói `a_price`.
    - Phần B: mỗi km sau tính `b_price_per_km`; nếu có `b_until_km` thì từ km đó trở đi đơn giá
      nhân thêm `b_factor` (vd 0,8 để chuyến xa rẻ hơn).
    Hai loại:
    - `standard` (Giá 2): giá mặc định, không thời hạn, KHÔNG áp voucher. Tại một thời điểm chỉ
      một bảng `standard` đang chạy.
    - `promo` (Giá 1): có `starts_at`/`ends_at`, trong khoảng đó mọi chuyến tính theo bảng này
      và được áp voucher; hết hạn thì tự quay về Giá 2. Các bảng `promo` đã xuất bản không được
      chồng thời gian lên nhau.
    Trạng thái: draft → active (xuất bản) → retired. Bảng đã xuất bản không sửa được — muốn đổi
    giá thì tạo bảng mới; chuyến cũ vẫn trỏ về đúng bảng đã tính cho nó (`trips.fare_table_id`).
    """

    __tablename__ = "fare_tables"
    __table_args__ = (Index("ix_fare_tables_kind_status", "kind", "status"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # standard | promo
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
    """Danh sách nhân sự được chỉ định sửa giá. Có quyền `pricing:rule:write` thôi chưa đủ —
    phải có tên ở đây. Chỉ người có `pricing:editor:manage` (quản trị hệ thống) thêm/bớt."""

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
