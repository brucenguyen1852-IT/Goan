"""Console: trang tổng quan và hàng chờ kiểm soát gian lận.

Hàng chờ gom mọi tín hiệu nghi ngờ do `fraud/guards.py` ghi lại (fake GPS, thông đồng, huỷ
hàng loạt, lạm dụng mã, nhận tiền mặt ngoài app). Hệ thống không tự phạt: người có quyền
`risk:penalty:approve` xem bằng chứng rồi xác nhận (thành một lần vi phạm) hoặc bỏ qua (mở lại
rút tiền). Bắt buộc ghi lý do; lý do và người quyết định được lưu cùng mục.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import (
    SETTLED_TRIP_STATUSES,
    DriverApprovalStatus,
    FraudReviewStatus,
    FraudType,
    OnlineStatus,
    TripStatus,
)
from app.core.exceptions import ConflictError, NotFoundError
from app.core.money import vnd
from app.core.pii import mask_name, mask_phone
from app.database import get_db
from app.deps import require_permission
from app.domains.fraud import private_deals, selfie
from app.domains.fraud.driver_router import TYPE_LABEL
from app.domains.fraud.models import FraudReviewQueue
from app.domains.iam.models import StaffUser
from app.domains.onboarding.service import doc_url
from app.domains.trips.models import Trip
from app.domains.users.models import DriverProfile, User

router = APIRouter(prefix="/ops", tags=["ops-risk"])
VN = timedelta(hours=7)


def _vn_day_start(now: datetime) -> datetime:
    local = (now + VN).date()
    return datetime(local.year, local.month, local.day, tzinfo=timezone.utc) - VN


# --- Tổng quan -------------------------------------------------------------------------


class DayPoint(BaseModel):
    day: str
    trips: int
    gmv: Decimal


class Overview(BaseModel):
    generated_at: datetime
    trips_today: int
    completed_today: int
    cancelled_today: int
    active_trips: int
    gmv_today: Decimal
    discount_today: Decimal
    drivers_online: int
    drivers_on_trip: int
    drivers_pending_approval: int
    risk_pending: int
    risk_payout_holds: int
    tickets_open: int
    last_7_days: list[DayPoint]
    hourly_today: list[int]


@router.get("/overview", response_model=Overview)
async def overview(
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission("ops:fleet:read")),
) -> Overview:
    now = datetime.now(timezone.utc)
    start = _vn_day_start(now)

    async def scalar(stmt) -> int:
        return int((await db.execute(stmt)).scalar_one() or 0)

    trips_today = await scalar(select(func.count(Trip.id)).where(Trip.requested_at >= start))
    completed_today = await scalar(
        select(func.count(Trip.id)).where(
            Trip.status.in_(SETTLED_TRIP_STATUSES), Trip.completed_at >= start
        )
    )
    cancelled_today = await scalar(
        select(func.count(Trip.id)).where(
            Trip.status.in_((TripStatus.CANCELLED_BY_RIDER, TripStatus.CANCELLED_BY_DRIVER)),
            Trip.requested_at >= start,
        )
    )
    active = await scalar(
        select(func.count(Trip.id)).where(
            Trip.status.in_(
                (
                    TripStatus.MATCHING,
                    TripStatus.MATCHED,
                    TripStatus.DRIVER_ARRIVING,
                    TripStatus.IN_PROGRESS,
                )
            )
        )
    )
    money = (
        await db.execute(
            select(
                func.coalesce(func.sum(Trip.final_fare), 0),
                func.coalesce(func.sum(Trip.discount_amount), 0),
            ).where(Trip.status.in_(SETTLED_TRIP_STATUSES), Trip.completed_at >= start)
        )
    ).one()
    online = await scalar(
        select(func.count(DriverProfile.user_id)).where(
            DriverProfile.online_status == OnlineStatus.ONLINE
        )
    )
    on_trip = await scalar(
        select(func.count(DriverProfile.user_id)).where(
            DriverProfile.online_status == OnlineStatus.ON_TRIP
        )
    )
    pending_drivers = await scalar(
        select(func.count(DriverProfile.user_id)).where(
            DriverProfile.approval_status == DriverApprovalStatus.PENDING
        )
    )
    pending_rows = (
        (
            await db.execute(
                select(FraudReviewQueue.details).where(
                    FraudReviewQueue.status == FraudReviewStatus.PENDING
                )
            )
        )
        .scalars()
        .all()
    )
    try:
        from app.domains.support.constants import TicketStatus
        from app.domains.support.models import SupportTicket

        tickets_open = await scalar(
            select(func.count(SupportTicket.id)).where(
                SupportTicket.status.notin_((TicketStatus.RESOLVED, TicketStatus.CLOSED))
            )
        )
    except Exception:  # pragma: no cover - phòng khi module CSKH tắt
        tickets_open = 0

    days: list[DayPoint] = []
    for back in range(6, -1, -1):
        d0 = start - timedelta(days=back)
        row = (
            await db.execute(
                select(func.count(Trip.id), func.coalesce(func.sum(Trip.final_fare), 0)).where(
                    Trip.status.in_(SETTLED_TRIP_STATUSES),
                    Trip.completed_at >= d0,
                    Trip.completed_at < d0 + timedelta(days=1),
                )
            )
        ).one()
        days.append(DayPoint(day=(d0 + VN).date().isoformat(), trips=int(row[0]), gmv=vnd(row[1])))

    hourly = [0] * 24
    times = (
        (await db.execute(select(Trip.requested_at).where(Trip.requested_at >= start)))
        .scalars()
        .all()
    )
    for t in times:
        if t is None:
            continue
        t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        hourly[(t + VN).hour] += 1

    return Overview(
        generated_at=now,
        trips_today=trips_today,
        completed_today=completed_today,
        cancelled_today=cancelled_today,
        active_trips=active,
        gmv_today=vnd(money[0]),
        discount_today=vnd(money[1]),
        drivers_online=online,
        drivers_on_trip=on_trip,
        drivers_pending_approval=pending_drivers,
        risk_pending=len(pending_rows),
        risk_payout_holds=sum(1 for d in pending_rows if (d or {}).get("hold_payout")),
        tickets_open=tickets_open,
        last_7_days=days,
        hourly_today=hourly,
    )


# --- Hàng chờ kiểm soát gian lận --------------------------------------------------------


class RiskPhoto(BaseModel):
    label: str
    url: str


class RiskItemOut(BaseModel):
    id: uuid.UUID
    kind: str
    kind_label: str
    reason: str
    score: float
    status: str
    created_at: datetime
    driver_id: uuid.UUID
    driver_name: str | None
    driver_phone: str | None
    driver_strikes: int
    occurrences: int
    hold_payout: bool
    trip_ids: list[str]
    evidence: dict
    photos: list[RiskPhoto] = []


class RiskDecision(BaseModel):
    confirmed: bool
    note: str = Field(min_length=5, max_length=500)


_INTERNAL_KEYS = {
    "kind",
    "trip_id",
    "trip_ids",
    "hold_payout",
    "occurrences",
    "decision",
    "block_online",
    "selfie",
    "reference",
    "message_id",
}


def _out(
    item: FraudReviewQueue,
    user: User | None,
    profile: DriverProfile | None,
    message: str | None = None,
) -> RiskItemOut:
    d = dict(item.details or {})
    kind = d.get("kind") or FraudType.OFF_APP_PAYMENT.value
    trips = [t for t in (d.get("trip_ids") or ([d["trip_id"]] if d.get("trip_id") else [])) if t]
    return RiskItemOut(
        id=item.id,
        kind=kind,
        kind_label=TYPE_LABEL.get(kind, kind),
        reason=item.reason,
        score=item.signal_score,
        status=item.status.value,
        created_at=item.created_at,
        driver_id=item.driver_id,
        driver_name=mask_name(user.full_name) if user else None,
        driver_phone=mask_phone(user.phone) if user else None,
        driver_strikes=profile.fraud_strikes if profile else 0,
        occurrences=int(d.get("occurrences", 1)),
        hold_payout=bool(d.get("hold_payout")),
        trip_ids=trips,
        evidence={
            **({"message": message} if message else {}),
            **{k: v for k, v in d.items() if k not in _INTERNAL_KEYS},
        },
        photos=[
            RiskPhoto(label=label, url=doc_url(d[key]))
            for key, label in (
                ("reference", "Ảnh gốc tại văn phòng"),
                ("selfie", "Selfie vừa chụp"),
            )
            if str(d.get(key) or "").startswith("private://driver-docs/")
        ],
    )


@router.get("/risk/queue", response_model=list[RiskItemOut])
async def risk_queue(
    status: FraudReviewStatus = Query(default=FraudReviewStatus.PENDING),
    limit: int = Query(default=100, ge=1, le=300),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission("risk:queue:read")),
) -> list[RiskItemOut]:
    stmt = (
        select(FraudReviewQueue, User, DriverProfile)
        .join(User, User.id == FraudReviewQueue.driver_id)
        .join(DriverProfile, DriverProfile.user_id == FraudReviewQueue.driver_id, isouter=True)
        .where(FraudReviewQueue.status == status)
        .order_by(FraudReviewQueue.signal_score.desc(), FraudReviewQueue.created_at.desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    said = await private_deals.message_bodies(db, [row[0] for row in rows])
    return [
        _out(item, user, profile, said.get(str((item.details or {}).get("message_id"))))
        for item, user, profile in rows
    ]


@router.post("/risk/queue/{item_id}/decide", response_model=RiskItemOut)
async def risk_decide(
    item_id: uuid.UUID,
    body: RiskDecision,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("risk:penalty:approve")),
) -> RiskItemOut:
    from app.domains.fraud import service as fraud_service
    from app.domains.trips import repository as trips_repo

    # Khoá dòng: hai người cùng bấm xác nhận thì tài xế chỉ được tính một lần vi phạm.
    item = await db.get(FraudReviewQueue, item_id, with_for_update=True)
    if item is None:
        raise NotFoundError("Không tìm thấy mục cần duyệt")
    if item.status is not FraudReviewStatus.PENDING:
        raise ConflictError("Mục này đã được xử lý")
    user = await db.get(User, item.driver_id)
    profile = (
        await db.execute(select(DriverProfile).where(DriverProfile.user_id == item.driver_id))
    ).scalar_one_or_none()

    details = dict(item.details or {})
    details["decision"] = {
        "by_staff_id": str(staff.id),
        "by": staff.full_name,
        "note": body.note,
        "confirmed": body.confirmed,
        "at": datetime.now(timezone.utc).isoformat(),
    }
    details["hold_payout"] = False  # quyết định xong thì thôi giữ tiền vì mục này
    item.details = details
    item.status = FraudReviewStatus.CONFIRMED if body.confirmed else FraudReviewStatus.CLEARED
    item.reviewed_at = datetime.now(timezone.utc)
    was_blocked = bool(details.get("block_online"))
    await selfie.settle(db, item, confirmed=body.confirmed)

    if body.confirmed and user is not None and profile is not None:
        kind = details.get("kind")
        fraud_type = (
            FraudType(kind) if kind in {t.value for t in FraudType} else FraudType.OFF_APP_PAYMENT
        )
        trip = None
        if details.get("trip_id"):
            trip = await trips_repo.get_trip(db, uuid.UUID(details["trip_id"]))
        await fraud_service.confirm_off_app_payment(
            db, profile=profile, user=user, trip=trip, fraud_type=fraud_type
        )
    else:
        await db.commit()
        if was_blocked:
            await selfie.tell_cleared(db, item.driver_id)
    await db.refresh(item)
    return _out(item, user, profile)
