import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import (
    SETTLED_TRIP_STATUSES,
    TERMINAL_TRIP_STATUSES,
    UserRole,
    UserStatus,
)
from app.core.exceptions import ConflictError, NotFoundError
from app.core.pii import mask_phone
from app.database import get_db
from app.deps import require_permission
from app.domains.company.schemas import NO_NUL, Dong, Text
from app.domains.iam.models import StaffUser
from app.domains.promotions.models import ReferralReward
from app.domains.support.models import SupportTicket
from app.domains.support.service import visible
from app.domains.trips.models import Trip
from app.domains.users import erasure
from app.domains.users.models import User
from app.domains.users.search import user_matches

router = APIRouter(prefix="/ops/customers", tags=["ops-users"])

SLEEP_DAYS = 30
READ = "user:profile:read"
LOCK = "user:account:lock"
Segment = Literal["all", "active", "sleeping", "never", "locked"]


class CustomerOut(BaseModel):
    id: uuid.UUID
    full_name: str
    phone_masked: str | None
    status: str
    created_at: datetime
    trips: int
    spent: Dong
    last_trip_at: datetime | None


class CustomerPage(BaseModel):
    total: int
    items: list[CustomerOut]


class CustomerTrip(BaseModel):
    id: uuid.UUID
    status: str
    requested_at: datetime | None
    pickup_address: str | None
    dropoff_address: str | None
    hire_minutes: int | None
    fare: Dong | None
    promo_code: str | None


class CustomerTicket(BaseModel):
    id: uuid.UUID
    code: str
    subject: str
    status: str
    created_at: datetime


class CustomerDetail(CustomerOut):
    vehicle: str | None
    cancelled: int
    invited: int = Field(description="Số bạn đã giới thiệu thành công")
    recent_trips: list[CustomerTrip]
    tickets: list[CustomerTicket]


class LockRequest(BaseModel):
    reason: Text = Field(min_length=10, max_length=500)


done_trips = (
    select(
        Trip.rider_id,
        func.count().label("trips"),
        func.sum(Trip.final_fare).label("spent"),
        func.max(Trip.completed_at).label("last"),
    )
    .where(Trip.status.in_(SETTLED_TRIP_STATUSES))
    .group_by(Trip.rider_id)
    .subquery()
)
_columns = (
    User,
    func.coalesce(done_trips.c.trips, 0),
    func.coalesce(done_trips.c.spent, 0),
    done_trips.c.last,
)


def _summary(user: User, trips: int, spent: object, last: datetime | None) -> dict:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "phone_masked": mask_phone(user.phone),
        "status": user.status.value,
        "created_at": user.created_at,
        "trips": trips,
        "spent": spent,
        "last_trip_at": last,
    }


@router.get("", response_model=CustomerPage)
async def list_customers(
    segment: Segment = "all",
    q: str = Query(default="", max_length=60, pattern=NO_NUL, description="Tên hoặc số điện thoại"),
    sort: Literal["recent", "spent", "trips"] = "recent",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(READ)),
) -> CustomerPage:
    """Danh sách khách kèm số chuyến, tiền đã đi và lần đi gần nhất."""
    edge = datetime.now(timezone.utc) - timedelta(days=SLEEP_DAYS)
    where: list[ColumnElement[bool]] = [
        User.role == UserRole.RIDER,
        User.phone.not_like(f"{erasure.ERASED_PHONE}%"),
    ]
    segments: dict[str, list[ColumnElement[bool]]] = {
        "all": [],
        "active": [done_trips.c.last >= edge],
        "sleeping": [done_trips.c.last < edge],
        "never": [done_trips.c.last.is_(None)],
        "locked": [User.status != UserStatus.ACTIVE],
    }
    where += segments[segment]
    if q.strip():
        where.append(user_matches(q))
    order = {
        "recent": func.coalesce(done_trips.c.last, User.created_at).desc(),
        "spent": func.coalesce(done_trips.c.spent, 0).desc(),
        "trips": func.coalesce(done_trips.c.trips, 0).desc(),
    }[sort]
    base = select(*_columns).outerjoin(done_trips, done_trips.c.rider_id == User.id).where(*where)
    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    rows = await db.execute(base.order_by(order, User.id).limit(limit).offset(offset))
    return CustomerPage(
        total=total or 0, items=[CustomerOut(**_summary(*row)) for row in rows.tuples()]
    )


async def _rider(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await db.get(User, user_id)
    if user is None or user.role is not UserRole.RIDER or erasure.is_erased(user):
        raise NotFoundError("Không tìm thấy khách này")
    return user


@router.get("/{user_id}", response_model=CustomerDetail)
async def read_customer(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(READ)),
) -> CustomerDetail:
    user = await _rider(db, user_id)
    row = (
        await db.execute(
            select(*_columns)
            .outerjoin(done_trips, done_trips.c.rider_id == User.id)
            .where(User.id == user_id)
        )
    ).one()
    trips = await db.scalars(
        select(Trip)
        .where(Trip.rider_id == user_id)
        .order_by(Trip.requested_at.desc().nulls_last())
        .limit(10)
    )
    tickets = await db.scalars(
        select(SupportTicket)
        .where(SupportTicket.subject_id == user_id, visible(staff))
        .order_by(SupportTicket.created_at.desc())
        .limit(10)
    )
    return CustomerDetail(
        **_summary(*row),
        vehicle=" ".join(filter(None, (user.vehicle_model, user.vehicle_plate))) or None,
        cancelled=await db.scalar(
            select(func.count())
            .select_from(Trip)
            .where(
                Trip.rider_id == user_id,
                Trip.status.in_(TERMINAL_TRIP_STATUSES),
                Trip.status.not_in(SETTLED_TRIP_STATUSES),
            )
        )
        or 0,
        invited=await db.scalar(
            select(func.count())
            .select_from(ReferralReward)
            .where(ReferralReward.referrer_user_id == user_id)
        )
        or 0,
        recent_trips=[
            CustomerTrip(
                id=t.id,
                status=t.status.value,
                requested_at=t.requested_at,
                pickup_address=t.pickup_address,
                dropoff_address=t.dropoff_address,
                hire_minutes=t.hire_minutes,
                fare=t.final_fare if t.final_fare is not None else t.estimated_fare,
                promo_code=t.promo_code,
            )
            for t in trips
        ],
        tickets=[
            CustomerTicket(
                id=t.id,
                code=t.code,
                subject=t.subject,
                status=t.status.value,
                created_at=t.created_at,
            )
            for t in tickets
        ],
    )


@router.post("/{user_id}/lock", status_code=204, response_model=None)
async def lock_customer(
    user_id: uuid.UUID,
    body: LockRequest,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(LOCK)),
) -> None:
    """Khoá khách. Đang có chuyến hoặc lịch hẹn thì phải xử lý xong chuyến đó trước."""
    user = await _rider(db, user_id)
    running = await db.scalar(
        select(Trip.id)
        .where(Trip.rider_id == user_id, Trip.status.not_in(TERMINAL_TRIP_STATUSES))
        .limit(1)
    )
    if running is not None:
        raise ConflictError("Khách đang có chuyến hoặc lịch hẹn. Xử lý xong chuyến rồi mới khoá")
    user.status = UserStatus.BANNED
    await db.commit()


@router.post("/{user_id}/unlock", status_code=204, response_model=None)
async def unlock_customer(
    user_id: uuid.UUID,
    body: LockRequest,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(LOCK)),
) -> None:
    (await _rider(db, user_id)).status = UserStatus.ACTIVE
    await db.commit()
