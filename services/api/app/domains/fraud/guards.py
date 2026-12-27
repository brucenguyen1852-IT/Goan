"""Lớp chặn gian lận hằng ngày — các kiểm tra rẻ, chạy ngay trong luồng chuyến.

Nguyên tắc (theo ECC security-reviewer: fail securely, không tin dữ liệu từ client):
- Toạ độ, thời gian do app gửi lên đều là dữ liệu KHÔNG đáng tin. Mọi con số dùng để tính
  tiền (quãng đường, phụ thu, phí huỷ, thưởng) phải đối chiếu với dấu vết máy chủ tự ghi.
- Tín hiệu nghi ngờ KHÔNG tự phạt người dùng: chỉ vào hàng chờ duyệt (FraudReviewQueue),
  có người xác nhận mới thành gậy. Tự phạt sai một tài xế thật đắt hơn để lọt một vụ nhỏ.
- Trong lúc chờ duyệt, tiền thưởng/rút tiền của tài xế bị giữ — đó là chỗ kẻ gian muốn lấy.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import FraudReviewStatus, FraudType
from app.core.geo import haversine_m
from app.core.logging import log_event
from app.domains.fraud.models import FraudReviewQueue

logger = logging.getLogger("goan.fraud.guards")


def implied_speed_kmh(
    lat1: float, lng1: float, t1: datetime, lat2: float, lng2: float, t2: datetime
) -> tuple[float, float]:
    """(khoảng cách mét, tốc độ km/h) giữa hai điểm. Thời gian 0 coi như 1 giây."""
    meters = haversine_m(lat1, lng1, lat2, lng2)
    seconds = max(abs((t2 - t1).total_seconds()), 1.0)
    return meters, meters / seconds * 3.6


def is_teleport(meters: float, speed_kmh: float) -> bool:
    return meters >= settings.GPS_JUMP_MIN_M and speed_kmh > settings.GPS_MAX_SPEED_KMH


def _plain(details: dict) -> dict:
    """Cột JSON không nhận Decimal, UUID, datetime."""
    return {
        k: v if isinstance(v, (int, float, str, bool, type(None))) else str(v)
        for k, v in details.items()
    }


async def open_review(
    db: AsyncSession,
    *,
    driver_id: uuid.UUID,
    kind: FraudType,
    reason: str,
    score: float,
    trip_id: uuid.UUID | None = None,
    hold_payout: bool = True,
    dedupe_hours: int = 24,
    **details,
) -> FraudReviewQueue | None:
    """Đưa tín hiệu vào hàng chờ duyệt. Cùng loại, cùng tài xế, còn chờ trong N giờ thì gộp."""
    since = datetime.now(timezone.utc) - timedelta(hours=dedupe_hours)
    rows = (
        (
            await db.execute(
                select(FraudReviewQueue).where(
                    FraudReviewQueue.driver_id == driver_id,
                    FraudReviewQueue.status == FraudReviewStatus.PENDING,
                    FraudReviewQueue.created_at >= since,
                )
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        if (row.details or {}).get("kind") == kind.value:
            merged = dict(row.details or {})
            merged["occurrences"] = int(merged.get("occurrences", 1)) + 1
            if trip_id is not None:
                trips = list(merged.get("trip_ids", []))
                if str(trip_id) not in trips:
                    trips.append(str(trip_id))
                merged["trip_ids"] = trips[-20:]
            # Dấu hiệu mới cùng loại nhưng khác chuyện: giữ lại cả hai, và nặng hơn thì phải giữ tiền.
            merged["hold_payout"] = bool(merged.get("hold_payout")) or hold_payout
            also = str(merged.get("also") or "")
            if reason not in row.reason and reason not in also:
                merged["also"] = "; ".join(x for x in (also, reason) if x)[:500]
            for k, v in _plain(details).items():
                merged.setdefault(k, v)
            row.details = merged
            row.signal_score = max(row.signal_score, score)
            await db.flush()
            return row
    item = FraudReviewQueue(
        driver_id=driver_id,
        reason=reason[:255],
        signal_score=score,
        details={
            "kind": kind.value,
            "trip_id": str(trip_id) if trip_id else None,
            "trip_ids": [str(trip_id)] if trip_id else [],
            "hold_payout": hold_payout,
            "occurrences": 1,
            **_plain(details),
        },
    )
    db.add(item)
    await db.flush()
    log_event(logger, "fraud_signal", driver_id=str(driver_id), kind=kind.value, reason=reason)
    return item


async def has_payout_hold(db: AsyncSession, driver_id: uuid.UUID) -> bool:
    """Tài xế có tín hiệu nghi ngờ đang chờ duyệt và đánh dấu giữ tiền."""
    rows = (
        (
            await db.execute(
                select(FraudReviewQueue.details).where(
                    FraudReviewQueue.driver_id == driver_id,
                    FraudReviewQueue.status == FraudReviewStatus.PENDING,
                )
            )
        )
        .scalars()
        .all()
    )
    return any((d or {}).get("hold_payout") for d in rows)


async def count_pair_trips(
    db: AsyncSession, rider_id: uuid.UUID, driver_id: uuid.UUID, since: datetime
) -> int:
    from app.core.constants import SETTLED_TRIP_STATUSES
    from app.domains.trips.models import Trip

    stmt = select(func.count(Trip.id)).where(
        Trip.rider_id == rider_id,
        Trip.driver_id == driver_id,
        Trip.status.in_(SETTLED_TRIP_STATUSES),
        Trip.completed_at >= since,
    )
    return int((await db.execute(stmt)).scalar_one())
