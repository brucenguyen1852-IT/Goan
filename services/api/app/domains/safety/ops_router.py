from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.core.pii import mask_phone
from app.database import get_db
from app.deps import require_permission
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.safety import repository as repo
from app.domains.safety import service
from app.domains.safety.models import SafetyAlert
from app.domains.safety.schemas import HandoverOut
from app.domains.trips.models import Trip
from app.domains.users.models import User

router = APIRouter(prefix="/ops/safety", tags=["ops-safety"])


class AlertOut(BaseModel):
    id: uuid.UUID
    status: str
    created_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    trip_id: uuid.UUID | None
    trip_status: str | None
    pickup_address: str | None
    dropoff_address: str | None
    hire_minutes: int | None
    raised_by_role: str
    raised_by_name: str | None
    raised_by_phone: str | None
    other_party_name: str | None
    other_party_phone: str | None
    lat: float | None
    lng: float | None
    note: str | None
    emergency_phone: str | None
    handled_note: str | None
    share_url: str | None


class AlertSummary(BaseModel):
    open: int


class HandleRequest(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


async def _out(db: AsyncSession, a: SafetyAlert, full_pii: bool) -> AlertOut:
    show = (lambda p: p) if full_pii else mask_phone
    trip = await db.get(Trip, a.trip_id) if a.trip_id else None
    raiser = await db.get(User, a.raised_by)
    other_id = None
    if trip is not None:
        other_id = trip.driver_id if a.raised_by_role == "rider" else trip.rider_id
    other = await db.get(User, other_id) if other_id else None
    return AlertOut(
        id=a.id,
        status=a.status,
        created_at=a.created_at,
        acknowledged_at=a.acknowledged_at,
        resolved_at=a.resolved_at,
        trip_id=a.trip_id,
        trip_status=trip.status.value if trip else None,
        pickup_address=trip.pickup_address if trip else None,
        dropoff_address=(trip.stop_address or trip.dropoff_address) if trip else None,
        hire_minutes=trip.hire_minutes if trip else None,
        raised_by_role=a.raised_by_role,
        raised_by_name=raiser.full_name if raiser else None,
        raised_by_phone=show(raiser.phone) if raiser else None,
        other_party_name=other.full_name if other else None,
        other_party_phone=show(other.phone) if other else None,
        lat=a.lat,
        lng=a.lng,
        note=a.note,
        emergency_phone=show(a.emergency_phone) if a.emergency_phone else None,
        handled_note=a.handled_note,
        share_url=service.share_url(trip.share_token)
        if trip is not None and trip.share_token
        else None,
    )


@router.get("/summary", response_model=AlertSummary)
async def alert_summary(
    staff: StaffUser = Depends(require_permission("ops:fleet:read")),
    db: AsyncSession = Depends(get_db),
) -> AlertSummary:
    return AlertSummary(open=await repo.count_unresolved(db))


@router.get("/alerts", response_model=list[AlertOut])
async def list_alerts(
    state: str = Query("active", pattern="^(active|all)$"),
    limit: int = Query(50, ge=1, le=200),
    staff: StaffUser = Depends(require_permission("ops:fleet:read")),
    db: AsyncSession = Depends(get_db),
) -> list[AlertOut]:
    """Cảnh báo SOS. `active` = chưa đóng. Số điện thoại hiện đầy đủ nếu có quyền xem PII —
    lúc khẩn cấp người trực cần gọi lại ngay."""
    q = select(SafetyAlert).order_by(SafetyAlert.created_at.desc()).limit(limit)
    if state == "active":
        q = q.where(SafetyAlert.status != "resolved")
    full = iam_service.has_permission(staff, "pii:phone:read")
    return [await _out(db, a, full) for a in await db.scalars(q)]


async def _get(db: AsyncSession, alert_id: uuid.UUID) -> SafetyAlert:
    a = await db.get(SafetyAlert, alert_id)
    if a is None:
        raise NotFoundError("Không tìm thấy cảnh báo")
    return a


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertOut)
async def acknowledge_alert(
    alert_id: uuid.UUID,
    payload: HandleRequest,
    staff: StaffUser = Depends(require_permission("safety:alert:handle")),
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    a = await _get(db, alert_id)
    if a.status != "open":
        raise ConflictError("Cảnh báo đã có người nhận")
    a.status = "acknowledged"
    a.acknowledged_at = datetime.now(timezone.utc)
    a.handled_by = staff.id
    if payload.note:
        a.handled_note = payload.note.strip()
    await db.commit()
    return await _out(db, a, iam_service.has_permission(staff, "pii:phone:read"))


@router.post("/alerts/{alert_id}/resolve", response_model=AlertOut)
async def resolve_alert(
    alert_id: uuid.UUID,
    payload: HandleRequest,
    staff: StaffUser = Depends(require_permission("safety:alert:handle")),
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    a = await _get(db, alert_id)
    if a.status == "resolved":
        raise ConflictError("Cảnh báo đã đóng")
    note = (payload.note or "").strip()
    if not note:
        raise ConflictError("Ghi lại đã xử lý thế nào trước khi đóng")
    now = datetime.now(timezone.utc)
    a.status = "resolved"
    a.acknowledged_at = a.acknowledged_at or now
    a.resolved_at = now
    a.handled_by = staff.id
    a.handled_note = note
    await db.commit()
    return await _out(db, a, iam_service.has_permission(staff, "pii:phone:read"))


@router.get("/trips/{trip_id}/handover", response_model=list[HandoverOut])
async def trip_handovers(
    trip_id: uuid.UUID,
    staff: StaffUser = Depends(require_permission("trip:trip:read_all")),
    db: AsyncSession = Depends(get_db),
) -> list[HandoverOut]:
    trip = await db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundError("Không tìm thấy chuyến")
    return await service.list_handovers(db, trip)
