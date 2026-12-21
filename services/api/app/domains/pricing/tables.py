"""Quản lý bảng giá hai phần (Giá 1 / Giá 2) và danh sách người được sửa giá.

Ai sửa được giá: phải có quyền `pricing:rule:write` (vai trò Quản lý giá) VÀ có tên trong
`pricing_editors`. Có quyền mà không có tên vẫn bị từ chối — đó là điểm khác với các quyền khác,
vì giá chạm trực tiếp vào doanh thu của mọi chuyến.
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.timeutil import ensure_utc
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.pricing.models import FareTable, PricingEditor

KINDS = ("standard", "promo")


async def is_editor(db: AsyncSession, staff: StaffUser) -> bool:
    return (await db.get(PricingEditor, staff.id)) is not None


async def assert_editor(db: AsyncSession, staff: StaffUser) -> None:
    iam_service.assert_permission(staff, "pricing:rule:write")
    if not await is_editor(db, staff):
        raise PermissionDeniedError(
            "Bạn có quyền giá nhưng chưa có tên trong danh sách người được sửa giá",
            details={"required": "pricing_editors", "email": staff.email},
        )


async def list_editors(db: AsyncSession) -> list[tuple[PricingEditor, StaffUser]]:
    rows = await db.execute(
        select(PricingEditor, StaffUser)
        .join(StaffUser, StaffUser.id == PricingEditor.staff_id)
        .order_by(PricingEditor.created_at)
    )
    return [(e, s) for e, s in rows.all()]


async def add_editor(db: AsyncSession, by: StaffUser, email: str) -> StaffUser:
    staff = (
        await db.execute(select(StaffUser).where(StaffUser.email == email.strip().lower()))
    ).scalar_one_or_none()
    if staff is None or not staff.is_active:
        raise NotFoundError("Không tìm thấy nhân sự đang hoạt động với email này")
    if not iam_service.has_permission(staff, "pricing:rule:write"):
        raise AppError("Người này chưa có vai trò Quản lý giá — gán vai trò trước rồi mới thêm")
    if await db.get(PricingEditor, staff.id) is None:
        db.add(PricingEditor(staff_id=staff.id, added_by_staff_id=by.id))
        await db.flush()
    return staff


async def remove_editor(db: AsyncSession, staff_id: uuid.UUID) -> None:
    row = await db.get(PricingEditor, staff_id)
    if row is None:
        raise NotFoundError("Người này không có trong danh sách")
    await db.delete(row)
    await db.flush()


async def list_tables(db: AsyncSession) -> list[FareTable]:
    rows = await db.execute(select(FareTable).order_by(FareTable.created_at.desc()))
    return list(rows.scalars().all())


async def get_table(db: AsyncSession, table_id: uuid.UUID) -> FareTable:
    t = await db.get(FareTable, table_id)
    if t is None:
        raise NotFoundError("Không tìm thấy bảng giá")
    return t


def _validate(
    *,
    kind: str,
    name: str | None = None,
    note: str | None = None,
    a_km: Decimal,
    a_price: Decimal,
    b_price_per_km: Decimal,
    b_until_km: Decimal | None,
    b_factor: Decimal,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> None:
    if kind not in KINDS:
        raise AppError("Loại bảng giá không hợp lệ")
    if a_km <= 0 or a_price <= 0 or b_price_per_km <= 0:
        raise AppError("Số km đầu, giá phần A và đơn giá phần B phải lớn hơn 0")
    if b_until_km is not None and b_until_km <= a_km:
        raise AppError("Mốc km áp hệ số phải lớn hơn số km đầu của phần A")
    if not Decimal("0.1") <= b_factor <= Decimal("3"):
        raise AppError("Hệ số phần B phải trong khoảng 0,1 đến 3")
    if kind == "promo":
        if starts_at is None or ends_at is None:
            raise AppError("Giá 1 phải có thời gian bắt đầu và kết thúc")
        if ensure_utc(ends_at) <= ensure_utc(starts_at):
            raise AppError("Thời gian kết thúc phải sau thời gian bắt đầu")
    elif starts_at is not None or ends_at is not None:
        raise AppError("Giá 2 là giá mặc định, không có thời hạn")


async def create_draft(db: AsyncSession, by: StaffUser, **data: object) -> FareTable:
    _validate(**data)  # type: ignore[arg-type]
    t = FareTable(**data, status="draft", created_by_staff_id=by.id)
    db.add(t)
    await db.flush()
    return t


async def update_draft(db: AsyncSession, table_id: uuid.UUID, **data: object) -> FareTable:
    t = await get_table(db, table_id)
    if t.status != "draft":
        raise ConflictError("Bảng giá đã xuất bản không sửa được — hãy tạo bảng mới")
    _validate(**data)  # type: ignore[arg-type]
    for k, v in data.items():
        setattr(t, k, v)
    await db.flush()
    return t


async def delete_draft(db: AsyncSession, table_id: uuid.UUID) -> None:
    t = await get_table(db, table_id)
    if t.status != "draft":
        raise ConflictError("Chỉ xoá được bảng giá nháp")
    await db.delete(t)
    await db.flush()


async def publish(db: AsyncSession, by: StaffUser, table_id: uuid.UUID) -> FareTable:
    """Xuất bản. Giá 2 mới thay Giá 2 cũ ngay; Giá 1 không được chồng thời gian Giá 1 khác."""
    t = await get_table(db, table_id)
    if t.status != "draft":
        raise ConflictError("Bảng giá này không còn ở trạng thái nháp")
    now = datetime.now(timezone.utc)
    if t.kind == "promo":
        assert t.starts_at is not None and t.ends_at is not None
        if ensure_utc(t.ends_at) <= now:
            raise AppError("Thời gian kết thúc đã qua")
        overlap = (
            await db.execute(
                select(FareTable.name).where(
                    FareTable.kind == "promo",
                    FareTable.status == "active",
                    FareTable.starts_at < t.ends_at,
                    FareTable.ends_at > t.starts_at,
                )
            )
        ).first()
        if overlap is not None:
            raise ConflictError(f"Trùng thời gian với Giá 1 đang chạy: {overlap[0]}")
    else:
        for old in (
            await db.execute(
                select(FareTable).where(FareTable.kind == "standard", FareTable.status == "active")
            )
        ).scalars():
            old.status = "retired"
            old.retired_at = now
    t.status = "active"
    t.published_by_staff_id = by.id
    t.published_at = now
    await db.flush()
    return t


async def retire(db: AsyncSession, table_id: uuid.UUID) -> FareTable:
    """Dừng Giá 1 trước hạn. Giá 2 chỉ được thay bằng cách xuất bản Giá 2 khác — không để hệ
    thống rơi về biểu giá cũ vì ai đó bấm nhầm."""
    t = await get_table(db, table_id)
    if t.status != "active":
        raise ConflictError("Bảng giá này không đang chạy")
    if t.kind == "standard":
        raise AppError("Muốn đổi Giá 2, hãy xuất bản một bảng Giá 2 mới")
    t.status = "retired"
    t.retired_at = datetime.now(timezone.utc)
    await db.flush()
    return t
