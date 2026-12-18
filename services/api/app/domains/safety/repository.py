import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.safety.models import SafetyAlert, TripHandover


async def get_handover(db: AsyncSession, trip_id: uuid.UUID, phase: str) -> TripHandover | None:
    return await db.scalar(
        select(TripHandover).where(TripHandover.trip_id == trip_id, TripHandover.phase == phase)
    )


async def list_handovers(db: AsyncSession, trip_id: uuid.UUID) -> list[TripHandover]:
    rows = await db.scalars(
        select(TripHandover)
        .where(TripHandover.trip_id == trip_id)
        .order_by(TripHandover.submitted_at)
    )
    return list(rows)


async def open_alert_for(
    db: AsyncSession, trip_id: uuid.UUID | None, user_id: uuid.UUID
) -> SafetyAlert | None:
    q = select(SafetyAlert).where(
        SafetyAlert.raised_by == user_id, SafetyAlert.status != "resolved"
    )
    q = (
        q.where(SafetyAlert.trip_id == trip_id)
        if trip_id
        else q.where(SafetyAlert.trip_id.is_(None))
    )
    return await db.scalar(q.order_by(SafetyAlert.created_at.desc()).limit(1))


async def count_unresolved(db: AsyncSession) -> int:
    return int(
        await db.scalar(
            select(func.count()).select_from(SafetyAlert).where(SafetyAlert.status == "open")
        )
        or 0
    )
