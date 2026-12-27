"""Tài xế kéo khách hoặc quán quen qua GoAn ra làm riêng.

Chuyến chạy hẳn ngoài app thì không máy nào thấy được, nên ở đây chỉ bắt những chỗ có để lại dấu:
tin nhắn rủ rê, chuyến bị huỷ rồi tài xế vẫn có mặt ở điểm đến, và lời báo của khách hay quán.
Mọi dấu hiệu chỉ vào hàng chờ người xem. Người đã bị xác nhận vi phạm thì tạm mất quyền được mời
trước ở quán mình đưa mã, và mất thưởng của mã đó.

Phần kéo người ta ở lại app nằm chỗ khác: khách gọi lại đúng tài xế quen (`matching/service.py`)
và thưởng cho người đưa mã (`partners/driver_points.py`).
"""

import logging
import re
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import FraudType, OnlineStatus, TripStatus
from app.core.exceptions import ConflictError, PermissionDeniedError
from app.core.geo import haversine_m
from app.domains.fraud import guards
from app.domains.fraud.models import FraudIncident, FraudReviewQueue
from app.domains.partners.models import Partner
from app.domains.trips.models import Trip
from app.domains.users.models import DriverProfile, User

logger = logging.getLogger("goan.fraud.private")

WATCH_KEY = "private:watch:{driver_id}"  # chuyến vừa huỷ, chờ xem tài xế có tới điểm đến không
CALLED_OFF = (
    TripStatus.CANCELLED_BY_RIDER,
    TripStatus.CANCELLED_BY_DRIVER,
    TripStatus.NO_DRIVER_FOUND,
)

# So trên chữ đã bỏ dấu: người ta nhắn cho nhau có dấu, không dấu, viết tắt lẫn lộn.
_INVITES = [
    re.compile(p)
    for p in (
        r"\b(di|chay|dat|lam|goi|book) (rieng|ngoai app|ngoai ung dung)\b",
        r"\b(khoi|khong can|khong|dung|ko|k) (can )?(qua|dat qua|dat tren|dat) (app|ung dung)\b",
        r"\bhuy (chuyen|app|cuoc|don)\b.{0,40}\b(rieng|ngoai|tien mat|re hon|bot|giam)\b",
        r"\b(re hon|bot|giam)\b.{0,20}\b(app|ung dung)\b",
        r"\b(lan sau|hom sau|bua sau|sau nay|mai mot)\b.{0,30}\b(goi|nhan|alo|lien he)\b"
        r".{0,20}\b(truc tiep|rieng|so nay|em|anh|minh|0\d{8,10})\b",
        r"\bzalo\b(?! ?pay)",
    )
]


def is_invite(body: str) -> bool:
    plain = unicodedata.normalize("NFD", body.lower()).replace("đ", "d")
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return any(p.search(plain) for p in _INVITES)


async def flag_message(
    db: AsyncSession, *, driver_id: uuid.UUID, trip_id: uuid.UUID | None, message_id: uuid.UUID
) -> None:
    """Không giữ tiền: một câu nhắn có thể vô tình. Chỉ ghi mã tin, không chép nội dung sang đây,
    để tin hết hạn lưu trữ thì ở đây cũng không còn đọc được."""
    await guards.open_review(
        db,
        driver_id=driver_id,
        kind=FraudType.OFF_APP_PAYMENT,
        reason="Tài xế nhắn tin có ý rủ khách đi riêng",
        score=0.4,
        trip_id=trip_id,
        hold_payout=False,
        message_id=message_id,
    )


async def watch_called_off(redis: Redis, trip: Trip, driver_id: uuid.UUID) -> None:
    """Hai bên đã gặp nhau rồi chuyến bị huỷ: để ý xem tài xế có vẫn chạy tới điểm đến không.

    Người gọi phải tự kiểm là tài xế đã tới gần điểm đón. Điểm đến sát điểm đón (đưa xe đi việc,
    chuyến quá ngắn) thì bỏ qua: đứng yên tại chỗ cũng thành "đã tới".
    """
    if trip.dropoff_lat is None or trip.dropoff_lng is None:
        return
    apart = haversine_m(trip.pickup_lat, trip.pickup_lng, trip.dropoff_lat, trip.dropoff_lng)
    if apart < settings.PRIVATE_DEAL_RADIUS_M * 4:
        return
    await redis.set(
        WATCH_KEY.format(driver_id=driver_id),
        str(trip.id),
        ex=settings.PRIVATE_DEAL_WATCH_HOURS * 3600,
    )


async def check_position(
    db: AsyncSession, redis: Redis, profile: DriverProfile, lat: float, lng: float
) -> bool:
    """Gọi ở mỗi lần tài xế gửi vị trí. Trả về True nếu vừa ghi một dấu hiệu."""
    key = WATCH_KEY.format(driver_id=profile.user_id)
    trip_id = await redis.get(key)
    if not trip_id:
        return False
    if profile.online_status is OnlineStatus.ON_TRIP:
        await redis.delete(key)  # đã nhận chuyến khác, đi tới đâu là việc của chuyến đó
        return False
    trip = await db.get(Trip, uuid.UUID(trip_id))
    if trip is None or trip.dropoff_lat is None or trip.dropoff_lng is None:
        await redis.delete(key)
        return False
    if haversine_m(lat, lng, trip.dropoff_lat, trip.dropoff_lng) > settings.PRIVATE_DEAL_RADIUS_M:
        return False
    await redis.delete(key)
    if trip.status not in CALLED_OFF:
        return False  # khách đã đi với tài xế khác qua app
    await guards.open_review(
        db,
        driver_id=profile.user_id,
        kind=FraudType.OFF_APP_PAYMENT,
        reason="Chuyến bị huỷ sau khi hai bên gặp nhau, nhưng tài xế vẫn có mặt ở điểm đến",
        score=0.8,
        trip_id=trip.id,
    )
    return True


async def report_by_rider(db: AsyncSession, trip: Trip, rider: User, note: str | None) -> None:
    if trip.rider_id != rider.id:
        raise PermissionDeniedError("Chỉ khách của chuyến mới báo được")
    if trip.driver_id is None:
        raise ConflictError("Chuyến này chưa có tài xế")
    extra: dict[str, Any] = {"rider_note": note.strip()[:300]} if note and note.strip() else {}
    await guards.open_review(
        db,
        driver_id=trip.driver_id,
        kind=FraudType.OFF_APP_PAYMENT,
        reason="Khách báo tài xế rủ đi riêng ngoài app",
        score=0.7,
        trip_id=trip.id,
        hold_payout=False,
        **extra,
    )
    await db.commit()


async def report_by_venue(db: AsyncSession, partner: Partner, note: str) -> bool:
    """Quán, gara báo về người đã đưa mã cho mình. Mã do GoAn ký thì không có ai để ghi."""
    if partner.created_by_driver_id is None:
        return False
    await guards.open_review(
        db,
        driver_id=partner.created_by_driver_id,
        kind=FraudType.OFF_APP_PAYMENT,
        reason="Quán báo tài xế đưa mã rủ làm riêng ngoài app",
        score=0.7,
        hold_payout=False,
        venue=partner.name,
        venue_note=note.strip()[:300],
    )
    await db.commit()
    return True


async def is_sidelined(db: AsyncSession, driver_id: uuid.UUID) -> bool:
    """Đã bị xác nhận kéo khách đi riêng gần đây."""
    since = datetime.now(timezone.utc) - timedelta(days=settings.PRIVATE_DEAL_SIDELINE_DAYS)
    stmt = (
        select(FraudIncident.id)
        .where(
            FraudIncident.driver_id == driver_id,
            FraudIncident.fraud_type == FraudType.OFF_APP_PAYMENT,
            FraudIncident.created_at >= since,
        )
        .limit(1)
    )
    return (await db.execute(stmt)).first() is not None


async def message_bodies(db: AsyncSession, items: list[FraudReviewQueue]) -> dict[str, str]:
    """Nội dung các tin bị gắn cờ, đọc tại chỗ cho người duyệt."""
    from app.domains.chat.models import Message

    ids = [uuid.UUID(i.details["message_id"]) for i in items if (i.details or {}).get("message_id")]
    if not ids:
        return {}
    rows = await db.execute(select(Message.id, Message.body).where(Message.id.in_(ids)))
    return {str(row[0]): row[1] for row in rows if row[1]}
