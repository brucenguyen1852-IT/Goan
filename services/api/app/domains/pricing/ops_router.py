"""Console: bảng giá hai phần (Giá 1 / Giá 2) và danh sách người được sửa giá."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import TimeBand
from app.core.exceptions import AppError, PermissionDeniedError
from app.core.money import round_to, vnd
from app.core.timeutil import ensure_utc
from app.database import get_db
from app.deps import get_current_staff, require_permission
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.pricing import service as pricing_service
from app.domains.pricing import tables
from app.domains.pricing.constants import Tariff
from app.domains.pricing.models import FareTable

router = APIRouter(prefix="/ops/pricing", tags=["ops-pricing"])


class FareTableIn(BaseModel):
    kind: str = Field(pattern="^(standard|promo)$")
    name: str = Field(min_length=3, max_length=120)
    a_km: Decimal = Field(gt=0, le=100)
    a_price: Decimal = Field(gt=0, le=10_000_000)
    b_price_per_km: Decimal = Field(gt=0, le=1_000_000)
    b_until_km: Decimal | None = Field(default=None, gt=0, le=1000)
    b_factor: Decimal = Field(default=Decimal("1"), gt=0, le=3)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    note: str | None = Field(default=None, max_length=500)


class FareTableOut(FareTableIn):
    id: str
    status: str
    created_at: datetime
    published_at: datetime | None
    retired_at: datetime | None
    running_now: bool


class PricingMe(BaseModel):
    is_editor: bool
    can_manage_editors: bool
    can_manage_vouchers: bool


class EditorOut(BaseModel):
    staff_id: str
    email: str
    full_name: str
    added_at: datetime


class EditorIn(BaseModel):
    email: str = Field(min_length=5, max_length=160)


class PreviewIn(BaseModel):
    distance_km: Decimal = Field(gt=0, le=500)
    time_band: TimeBand = TimeBand.NORMAL
    table_id: uuid.UUID | None = None
    table: FareTableIn | None = None


class PreviewOut(BaseModel):
    part_a: Decimal
    part_b: Decimal
    total: Decimal


def _out(t: FareTable, now: datetime) -> FareTableOut:
    running = t.status == "active" and (
        t.kind == "standard"
        or (
            t.starts_at is not None
            and t.ends_at is not None
            and ensure_utc(t.starts_at) <= now < ensure_utc(t.ends_at)
        )
    )
    return FareTableOut(
        id=str(t.id),
        kind=t.kind,
        name=t.name,
        a_km=t.a_km,
        a_price=t.a_price,
        b_price_per_km=t.b_price_per_km,
        b_until_km=t.b_until_km,
        b_factor=t.b_factor,
        starts_at=t.starts_at,
        ends_at=t.ends_at,
        note=t.note,
        status=t.status,
        created_at=t.created_at,
        published_at=t.published_at,
        retired_at=t.retired_at,
        running_now=running,
    )


async def _viewer(staff: StaffUser = Depends(get_current_staff)) -> StaffUser:
    """Xem bảng giá: người sửa giá hoặc Marketing (để canh voucher theo thời gian Giá 1)."""
    if not (
        iam_service.has_permission(staff, "pricing:rule:write")
        or iam_service.has_permission(staff, "pricing:promo:write")
    ):
        raise PermissionDeniedError(
            "Thiếu quyền 'pricing:rule:write'",
            details={"required_permission": "pricing:rule:write", "email": staff.email},
        )
    return staff


async def _editor(
    staff: StaffUser = Depends(get_current_staff), db: AsyncSession = Depends(get_db)
) -> StaffUser:
    await tables.assert_editor(db, staff)
    return staff


@router.get("/me", response_model=PricingMe)
async def ops_pricing_me(
    staff: StaffUser = Depends(get_current_staff), db: AsyncSession = Depends(get_db)
) -> PricingMe:
    return PricingMe(
        is_editor=iam_service.has_permission(staff, "pricing:rule:write")
        and await tables.is_editor(db, staff),
        can_manage_editors=iam_service.has_permission(staff, "pricing:editor:manage"),
        can_manage_vouchers=iam_service.has_permission(staff, "pricing:promo:write"),
    )


@router.get("/tables", response_model=list[FareTableOut])
async def ops_list_fare_tables(
    _: StaffUser = Depends(_viewer), db: AsyncSession = Depends(get_db)
) -> list[FareTableOut]:
    now = datetime.now(timezone.utc)
    out = [_out(t, now) for t in await tables.list_tables(db)]
    # Đang có Giá 1 chạy thì Giá 2 tạm nhường — chỉ đánh dấu đúng một bảng "đang áp dụng".
    if any(o.running_now and o.kind == "promo" for o in out):
        for o in out:
            if o.kind == "standard":
                o.running_now = False
    return out


@router.post("/tables", response_model=FareTableOut, status_code=201)
async def ops_create_fare_table(
    payload: FareTableIn, staff: StaffUser = Depends(_editor), db: AsyncSession = Depends(get_db)
) -> FareTableOut:
    t = await tables.create_draft(db, staff, **payload.model_dump())
    await db.commit()
    return _out(t, datetime.now(timezone.utc))


@router.put("/tables/{table_id}", response_model=FareTableOut)
async def ops_update_fare_table(
    table_id: uuid.UUID,
    payload: FareTableIn,
    _: StaffUser = Depends(_editor),
    db: AsyncSession = Depends(get_db),
) -> FareTableOut:
    t = await tables.update_draft(db, table_id, **payload.model_dump())
    await db.commit()
    return _out(t, datetime.now(timezone.utc))


@router.delete("/tables/{table_id}", status_code=204)
async def ops_delete_fare_table(
    table_id: uuid.UUID, _: StaffUser = Depends(_editor), db: AsyncSession = Depends(get_db)
) -> None:
    await tables.delete_draft(db, table_id)
    await db.commit()


@router.post("/tables/{table_id}/publish", response_model=FareTableOut)
async def ops_publish_fare_table(
    table_id: uuid.UUID, staff: StaffUser = Depends(_editor), db: AsyncSession = Depends(get_db)
) -> FareTableOut:
    t = await tables.publish(db, staff, table_id)
    await db.commit()
    return _out(t, datetime.now(timezone.utc))


@router.post("/tables/{table_id}/retire", response_model=FareTableOut)
async def ops_retire_fare_table(
    table_id: uuid.UUID, _: StaffUser = Depends(_editor), db: AsyncSession = Depends(get_db)
) -> FareTableOut:
    t = await tables.retire(db, table_id)
    await db.commit()
    return _out(t, datetime.now(timezone.utc))


@router.post("/preview", response_model=PreviewOut)
async def ops_preview_fare(
    payload: PreviewIn, _: StaffUser = Depends(_viewer), db: AsyncSession = Depends(get_db)
) -> PreviewOut:
    """Thử giá một quãng đường theo bảng (đã lưu hoặc đang soạn) trước khi xuất bản."""
    if payload.table_id is not None:
        t = pricing_service.tariff_of(await tables.get_table(db, payload.table_id))
    elif payload.table is not None:
        tables._validate(**payload.table.model_dump())
        t = Tariff(
            a_km=payload.table.a_km,
            a_price=payload.table.a_price,
            b_price_per_km=payload.table.b_price_per_km,
            b_until_km=payload.table.b_until_km,
            b_factor=payload.table.b_factor,
        )
    else:
        raise AppError("Chọn bảng giá để thử")
    a, b = pricing_service.tariff_parts(t, payload.distance_km)
    f = pricing_service.band_factor(payload.time_band)
    return PreviewOut(
        part_a=vnd(a * f),
        part_b=vnd(b * f),
        total=round_to(vnd(a * f) + vnd(b * f), settings.FARE_ROUND_TO),
    )


@router.get("/editors", response_model=list[EditorOut])
async def ops_list_pricing_editors(
    _: StaffUser = Depends(_viewer), db: AsyncSession = Depends(get_db)
) -> list[EditorOut]:
    return [
        EditorOut(staff_id=str(s.id), email=s.email, full_name=s.full_name, added_at=e.created_at)
        for e, s in await tables.list_editors(db)
    ]


@router.post("/editors", response_model=EditorOut, status_code=201)
async def ops_add_pricing_editor(
    payload: EditorIn,
    staff: StaffUser = Depends(require_permission("pricing:editor:manage")),
    db: AsyncSession = Depends(get_db),
) -> EditorOut:
    s = await tables.add_editor(db, staff, payload.email)
    await db.commit()
    return EditorOut(
        staff_id=str(s.id),
        email=s.email,
        full_name=s.full_name,
        added_at=datetime.now(timezone.utc),
    )


@router.delete("/editors/{staff_id}", status_code=204)
async def ops_remove_pricing_editor(
    staff_id: uuid.UUID,
    _: StaffUser = Depends(require_permission("pricing:editor:manage")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await tables.remove_editor(db, staff_id)
    await db.commit()
