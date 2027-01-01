from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core import alerts
from app.core.constants import TripActorType, TripEventType, TripStatus, UserRole, UserStatus
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.images import require_image
from app.core.logging import log_event
from app.core.timeutil import ensure_utc
from app.domains.auth import service as auth_service
from app.domains.notifications import service as notifications
from app.domains.safety import repository as repo
from app.domains.safety.models import SafetyAlert, TripHandover
from app.domains.safety.schemas import HandoverOut, HandoverSubmit
from app.domains.trips import events as trip_events
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from app.domains.trips.models import Trip
from app.domains.users.models import User
from app.integrations import sms
from app.redis_client import get_redis
from app.websocket.events import ServerEvent
from app.workers.queue import enqueue

logger = logging.getLogger("goan.safety")

PHOTO_ROOT = Path("var/private/handover")
PHOTO_TYPES = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/heic": "heic",
}
PHOTO_URL_TTL = 900
SHRINK_OVER_BYTES = 700_000
ACTIVE = {
    TripStatus.MATCHED,
    TripStatus.DRIVER_ARRIVING,
    TripStatus.QR_VERIFIED,
    TripStatus.IN_PROGRESS,
}


def _strip_accents(text: str) -> str:
    import unicodedata

    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _sign(key: str, exp: int) -> str:
    return hmac.new(
        settings.JWT_SECRET.encode(), f"handover:{key}:{exp}".encode(), hashlib.sha256
    ).hexdigest()[:32]


def photo_url(key: str) -> str:
    exp = int(time.time()) + PHOTO_URL_TTL
    base = settings.PUBLIC_BASE_URL.rstrip("/")
    return f"{base}{settings.API_V1_PREFIX}/public/handover-photo/{key.removeprefix('handover/')}?e={exp}&s={_sign(key, exp)}"


def resolve_photo(key: str, exp: int, sig: str) -> Path:
    if exp < int(time.time()) or not hmac.compare_digest(sig.encode(), _sign(key, exp).encode()):
        raise PermissionDeniedError("Đường dẫn ảnh đã hết hạn")
    parts = key.split("/")
    if len(parts) != 3 or parts[0] != "handover" or "." not in parts[2] or ".." in key:
        raise NotFoundError("Không tìm thấy ảnh")
    path = PHOTO_ROOT / parts[1] / parts[2]
    if not path.is_file():
        raise NotFoundError("Không tìm thấy ảnh")
    return path


def _assert_driver(trip: Trip, user: User) -> None:
    if trip.driver_id != user.id:
        raise PermissionDeniedError("Chỉ tài xế của chuyến mới lập biên bản")


async def save_photo(trip: Trip, driver: User, content_type: str, data: bytes) -> str:
    _assert_driver(trip, driver)
    if trip.status not in (TripStatus.DRIVER_ARRIVING, TripStatus.IN_PROGRESS):
        raise ConflictError("Chỉ chụp ảnh biên bản lúc nhận xe hoặc trả xe")
    trips_service.assert_met(trip)
    ext = PHOTO_TYPES.get((content_type or "").lower())
    if ext is None:
        raise AppError("Chỉ nhận ảnh JPG, PNG, WEBP hoặc HEIC")
    if len(data) > settings.HANDOVER_PHOTO_MAX_BYTES:
        raise AppError("Ảnh quá lớn, chụp lại với chất lượng thấp hơn")
    if len(data) < 1024:
        raise AppError("Ảnh trống hoặc hỏng, chụp lại")
    ext = require_image(data)
    folder = PHOTO_ROOT / str(trip.id)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    (folder / name).write_bytes(data)
    return f"handover/{trip.id}/{name}"


def _to_out(h: TripHandover) -> HandoverOut:
    return HandoverOut(
        phase=h.phase,
        photo_urls=[photo_url(k) for k in h.photo_keys or []],
        odometer_km=h.odometer_km,
        fuel_level=h.fuel_level,
        belongings=h.belongings,
        note=h.note,
        submitted_at=h.submitted_at,
        rider_status=h.rider_status,
        rider_note=h.rider_note,
        rider_responded_at=h.rider_responded_at,
    )


async def shrink_photos(db: AsyncSession, trip_id: uuid.UUID) -> int:
    from app.integrations.face import shrink_photo

    count = 0
    for handover in await repo.list_handovers(db, trip_id):
        for key in handover.photo_keys or []:
            path = PHOTO_ROOT / str(trip_id) / key.rsplit("/", 1)[-1]
            if (
                path.suffix in {".jpg", ".png", ".webp"}
                and path.is_file()
                and path.stat().st_size > SHRINK_OVER_BYTES
            ):
                count += await shrink_photo(path, settings.HANDOVER_PHOTO_KEEP_PX)
    return count


async def list_handovers(
    db: AsyncSession, trip: Trip, viewer: User | None = None
) -> list[HandoverOut]:
    hide_key = (
        trip.errand_overnight
        and viewer is not None
        and viewer.id == trip.driver_id
        and trip.status is not TripStatus.IN_PROGRESS
    )
    return [
        _to_out(h)
        for h in await repo.list_handovers(db, trip.id)
        if not (hide_key and h.phase == "dropoff")
    ]


async def _tell_handover(trip: Trip, user_id: uuid.UUID | None) -> None:
    if user_id is not None:
        await notifications.notify_user(
            user_id,
            ServerEvent.TRIP_STATUS_CHANGED,
            trip_id=str(trip.id),
            status=trip.status.value,
        )


async def submit_handover(
    db: AsyncSession, trip: Trip, driver: User, payload: HandoverSubmit
) -> HandoverOut:
    await trips_repo.lock_trip(db, trip)
    _assert_driver(trip, driver)
    if payload.phase == "pickup":
        if trip.status is not TripStatus.DRIVER_ARRIVING or trip.driver_arrived_at is None:
            raise ConflictError('Bấm "Đã tới điểm đón" trước, rồi mới lập biên bản nhận xe')
        trips_service.assert_met(trip)
    elif trip.status is not TripStatus.IN_PROGRESS:
        raise ConflictError("Chỉ lập biên bản trả xe khi chuyến đang chạy")
    elif trip.service == "errand" and trip.errand_left_at is None:
        raise ConflictError("Xong việc và đưa xe về rồi mới chụp ảnh trả xe")

    keys = list(dict.fromkeys(payload.photo_keys))
    if trip.errand_overnight and payload.phase == "dropoff":
        if len(keys) < settings.OVERNIGHT_RETURN_MIN_PHOTOS:
            raise AppError("Cần ít nhất 2 ảnh: xe ở chỗ đỗ và chỗ để chìa khoá")
    elif len(keys) < settings.HANDOVER_MIN_PHOTOS:
        raise AppError(f"Cần ít nhất {settings.HANDOVER_MIN_PHOTOS} ảnh: trước, sau, hai bên xe")
    if len(keys) > settings.HANDOVER_MAX_PHOTOS:
        raise AppError(f"Tối đa {settings.HANDOVER_MAX_PHOTOS} ảnh")
    prefix = f"handover/{trip.id}/"
    for k in keys:
        if (
            not k.startswith(prefix)
            or "/" in k[len(prefix) :]
            or not (PHOTO_ROOT / str(trip.id) / k[len(prefix) :]).is_file()
        ):
            raise AppError("Có ảnh không thuộc chuyến này, chụp lại")

    h = await repo.get_handover(db, trip.id, payload.phase)
    if h is None:
        h = TripHandover(trip_id=trip.id, phase=payload.phase, submitted_by=driver.id)
        db.add(h)
    h.photo_keys = keys
    h.odometer_km = payload.odometer_km
    h.fuel_level = payload.fuel_level
    h.belongings = (payload.belongings or "").strip() or None
    h.note = (payload.note or "").strip() or None
    h.submitted_at = datetime.now(timezone.utc)
    h.rider_status = "pending"
    h.rider_note = None
    h.rider_responded_at = None
    await trip_events.record(
        db,
        trip.id,
        TripEventType.HANDOVER_SUBMITTED,
        actor_type=TripActorType.DRIVER,
        actor_id=driver.id,
        phase=payload.phase,
        photos=len(keys),
        odometer_km=payload.odometer_km,
        fuel_level=payload.fuel_level,
    )
    await db.flush()
    if payload.phase != "pickup" or not await trips_service.start_when_ready(
        db, trip, TripActorType.DRIVER, driver.id, TripEventType.HANDOVER_SUBMITTED
    ):
        await db.commit()
    await db.refresh(h)
    await _tell_handover(trip, trip.rider_id)
    enqueue("app.workers.tasks.shrink_handover_photos", str(trip.id), countdown=60)
    if payload.phase == "dropoff":
        return _to_out(h)
    try:
        await notifications.send_push(
            db,
            trip.rider_id,
            title="Biên bản nhận xe",
            body="Tài xế đã chụp ảnh xe lúc nhận. Mở app để xem, có gì chưa đúng thì báo ngay.",
            data={"type": "handover", "trip_id": str(trip.id)},
        )
    except Exception:
        logger.exception("handover_push_failed")
    return _to_out(h)


async def respond_handover(
    db: AsyncSession, trip: Trip, rider: User, phase: str, agree: bool, note: str | None
) -> HandoverOut:
    if trip.rider_id != rider.id:
        raise PermissionDeniedError("Chỉ khách của chuyến mới xác nhận biên bản")
    h = await repo.get_handover(db, trip.id, phase)
    if h is None:
        raise NotFoundError("Chưa có biên bản này")
    if h.rider_status != "pending":
        raise ConflictError("Biên bản đã được phản hồi")
    if phase == "dropoff" and trip.completed_at is not None:
        deadline = ensure_utc(trip.completed_at) + timedelta(
            hours=settings.HANDOVER_DISPUTE_WINDOW_HOURS
        )
        if datetime.now(timezone.utc) > deadline:
            raise ConflictError("Đã quá hạn phản hồi biên bản trả xe")
    note = (note or "").strip() or None
    if not agree and not note:
        raise AppError("Ghi rõ điểm chưa đúng (vd: vết trầy mới ở cửa sau bên phải)")
    h.rider_status = "confirmed" if agree else "disputed"
    h.rider_note = note
    h.rider_responded_at = datetime.now(timezone.utc)
    await trip_events.record(
        db,
        trip.id,
        TripEventType.HANDOVER_CONFIRMED if agree else TripEventType.HANDOVER_DISPUTED,
        actor_type=TripActorType.RIDER,
        actor_id=rider.id,
        phase=phase,
        note=note,
    )
    await db.commit()
    await _tell_handover(trip, trip.driver_id)
    if not agree:
        from app.domains.support import service as support_service
        from app.domains.support.constants import TicketCategory, TicketPriority

        label = "nhận xe" if phase == "pickup" else "trả xe"
        ticket = await support_service.create_ticket(
            db,
            user=rider,
            subject=f"Khiếu nại biên bản {label}",
            category=TicketCategory.DRIVER_CONDUCT,
            priority=TicketPriority.HIGH,
            trip_id=trip.id,
            body=note,
        )
        h.ticket_id = ticket.id
        await db.commit()
    await db.refresh(h)
    return _to_out(h)


async def ensure_share_token(db: AsyncSession, trip: Trip) -> str:
    if not trip.share_token:
        trip.share_token = secrets.token_urlsafe(18)
        await db.commit()
    return trip.share_token


def share_url(token: str) -> str:
    return f"{settings.PUBLIC_BASE_URL.rstrip('/')}/t/{token}"


async def create_share_link(db: AsyncSession, trip: Trip, user: User) -> str:
    if user.id not in {trip.rider_id, trip.driver_id}:
        raise PermissionDeniedError("Không có quyền với chuyến này")
    if user.id != trip.rider_id:
        raise PermissionDeniedError("Chỉ khách mới chia sẻ được link theo dõi chuyến")
    if trip.status not in ACTIVE and trip.status not in (TripStatus.REQUESTED, TripStatus.MATCHING):
        raise ConflictError("Chuyến đã kết thúc, không chia sẻ được nữa")
    return share_url(await ensure_share_token(db, trip))


def _plain_name(name: str | None) -> str:
    words = "".join(
        c if c.isalpha() or c in " '-" else "." for c in unicodedata.normalize("NFC", name or "")
    ).split()
    return " ".join(w for w in words if "." not in w)[:30].strip()


async def _push_passenger(db: AsyncSession, trip: Trip, booker: User, link: str) -> bool:
    """Người đi có app GoAn thì nhận mã qua thông báo, khỏi tốn một tin SMS."""
    from sqlalchemy import select

    passenger_id = await db.scalar(
        select(User.id).where(
            User.phone == trip.passenger_phone,
            User.role == UserRole.RIDER,
            User.status == UserStatus.ACTIVE,
            User.phone_verified.is_(True),
        )
    )
    if passenger_id is None:
        return False
    given = (_plain_name(booker.full_name).split() or ["Người quen"])[-1]
    delivered = await notifications.send_push(
        db,
        passenger_id,
        title=f"Mã nhận xe của bạn: {trip.passenger_pin}",
        body=f"{given} đã đặt tài xế lái hộ đưa bạn về. Đọc mã này cho tài xế khi gặp.",
        data={"type": "passenger_pin", "url": link},
    )
    return delivered > 0


async def notify_passenger_booked(db: AsyncSession, trip: Trip, booker: User) -> None:
    if not trip.passenger_phone or not trip.passenger_pin:
        return
    redis = get_redis()
    await auth_service.consume_recipient_quota(redis, trip.passenger_phone)
    link = share_url(await ensure_share_token(db, trip))
    if await _push_passenger(db, trip, booker, link):
        return
    if sms.sends_texts():
        await auth_service.consume_sms_budget(redis, f"rider:{booker.id}")
    who = _plain_name(booker.full_name) or "Nguoi quen cua ban"
    text = _strip_accents(
        f"GoAn: {who} da dat tai xe lai ho dua ban ve. Ma nhan xe: {trip.passenger_pin} "
        f"- doc ma nay cho tai xe khi gap. Theo doi: {link}"
    )
    await sms.send_text(trip.passenger_phone, text)


async def raise_sos(
    db: AsyncSession,
    trip: Trip,
    user: User,
    *,
    lat: float | None,
    lng: float | None,
    note: str | None,
    emergency_phone: str | None,
) -> tuple[SafetyAlert, str | None, bool]:
    if user.id not in {trip.rider_id, trip.driver_id}:
        raise PermissionDeniedError("Không có quyền với chuyến này")
    if trip.queued and user.id == trip.driver_id:
        trip = await trips_repo.get_driving_trip(db, user.id) or trip
    if trip.status not in ACTIVE:
        ended = trip.completed_at or trip.cancelled_at
        if ended is None or datetime.now(timezone.utc) - ensure_utc(ended) > timedelta(hours=1):
            raise ConflictError("Chuyến đã kết thúc. Nếu nguy hiểm, gọi ngay 113")

    existing = await repo.open_alert_for(db, trip.id, user.id)
    link = share_url(await ensure_share_token(db, trip)) if trip.status in ACTIVE else None
    if existing is not None:
        if lat is not None and lng is not None:
            existing.lat, existing.lng = lat, lng
            await db.commit()
        return existing, link, False

    role = "driver" if user.id == trip.driver_id else "rider"
    phone = None
    if emergency_phone:
        from app.core.phone import InvalidPhoneError, normalize_phone

        try:
            phone = normalize_phone(emergency_phone)
        except InvalidPhoneError:
            phone = None
    alert = SafetyAlert(
        trip_id=trip.id,
        raised_by=user.id,
        raised_by_role=role,
        lat=lat,
        lng=lng,
        note=(note or "").strip() or None,
        emergency_phone=phone,
    )
    db.add(alert)
    await trip_events.record(
        db,
        trip.id,
        TripEventType.SOS_RAISED,
        actor_type=TripActorType.DRIVER if role == "driver" else TripActorType.RIDER,
        actor_id=user.id,
        lat=lat,
        lng=lng,
    )
    await db.commit()
    await db.refresh(alert)
    log_event(logger, "sos_raised", trip_id=str(trip.id), role=role, alert_id=str(alert.id))

    try:
        from app.domains.support import service as support_service
        from app.domains.support.constants import TicketCategory, TicketPriority

        ticket = await support_service.create_ticket(
            db,
            user=user,
            subject="SOS trong chuyến",
            category=TicketCategory.SAFETY,
            priority=TicketPriority.URGENT,
            trip_id=trip.id,
            body=alert.note or ("Tài xế bấm SOS." if role == "driver" else "Khách bấm SOS."),
        )
        alert.ticket_id = ticket.id
        await db.commit()
    except Exception:
        await db.rollback()
        await db.refresh(alert)
        await db.refresh(user)
        logger.exception("sos_ticket_failed")
    alerts.sos(role)

    notified = False
    if phone:
        who = user.full_name or user.phone
        where = (
            f" Vi tri: https://maps.google.com/?q={lat},{lng}"
            if lat is not None and lng is not None
            else ""
        )
        text = _strip_accents(f"GoAn KHAN CAP: {who} vua bam SOS trong chuyen lai ho.{where}")
        if link:
            text += f" Theo doi: {link}"
        try:
            notified = await sms.send_text(phone, text)
        except Exception:
            logger.exception("sos_sms_failed")
    return alert, link, notified


STATUS_LABEL = {
    TripStatus.REQUESTED: "Đang tìm tài xế",
    TripStatus.MATCHING: "Đang tìm tài xế",
    TripStatus.MATCHED: "Tài xế đã nhận chuyến",
    TripStatus.DRIVER_ARRIVING: "Tài xế đang tới điểm đón",
    TripStatus.QR_VERIFIED: "Đang trên đường",
    TripStatus.IN_PROGRESS: "Đang trên đường",
    TripStatus.COMPLETED: "Đã tới nơi",
    TripStatus.RATED: "Đã tới nơi",
    TripStatus.CANCELLED_BY_RIDER: "Chuyến đã huỷ",
    TripStatus.CANCELLED_BY_DRIVER: "Chuyến đã huỷ",
    TripStatus.NO_DRIVER_FOUND: "Chưa tìm được tài xế",
}


async def public_track(db: AsyncSession, token: str) -> dict:
    from sqlalchemy import select

    from app.domains.trips import repository as trips_repo
    from app.domains.users import repository as users_repo

    if not token or len(token) > 40:
        raise NotFoundError("Link không tồn tại")
    trip = await db.scalar(select(Trip).where(Trip.share_token == token))
    if trip is None:
        raise NotFoundError("Link không tồn tại")
    ended = trip.completed_at or trip.cancelled_at
    if ended is not None and datetime.now(timezone.utc) - ensure_utc(ended) > timedelta(
        minutes=settings.SHARE_LINK_GRACE_MINUTES
    ):
        raise NotFoundError("Link đã hết hạn")

    live = trip.status in ACTIVE
    label = STATUS_LABEL.get(trip.status, trip.status.value)
    to_stop = trip.service == "errand" and trip.errand_left_at is None
    if trip.service == "errand" and trip.status is TripStatus.IN_PROGRESS:
        if to_stop:
            label = "Xe đang ở nơi làm việc" if trip.errand_arrived_at else "Đang đưa xe đi"
        else:
            label = "Đang đưa xe về"
    if trip.hire_minutes and trip.status is TripStatus.IN_PROGRESS:
        label = f"Đang thuê tài xế {trip.hire_minutes // 60} giờ"
    if trip.queued:
        label = "Tài xế sắp xong chuyến trước, rồi tới đón"
    driver = None
    position = None
    if trip.driver_id is not None:
        duser = await db.get(User, trip.driver_id)
        profile = await users_repo.get_driver_profile_by_user(db, trip.driver_id)
        given = duser.full_name.split()[-1] if duser and duser.full_name else None
        driver = {
            "name": f"Tài xế {given}" if given else "Tài xế GoAn",
            "rating": str(profile.rating_avg)
            if profile and profile.rating_avg is not None
            else None,
        }
        if live and not trip.queued:
            last = await trips_repo.last_gps_log(db, trip.id)
            if last is not None:
                position = {
                    "lat": last.lat,
                    "lng": last.lng,
                    "at": ensure_utc(last.recorded_at).isoformat(),
                }
            elif profile and profile.current_lat is not None:
                position = {"lat": profile.current_lat, "lng": profile.current_lng, "at": None}
    return {
        "status": trip.status.value,
        "status_label": label,
        "live": live,
        "dropoff_label": "Nơi kết thúc" if trip.hire_minutes else "Điểm đến",
        "pickup": {"lat": trip.pickup_lat, "lng": trip.pickup_lng, "address": trip.pickup_address},
        "dropoff": {
            "lat": trip.stop_lat if to_stop else trip.dropoff_lat,
            "lng": trip.stop_lng if to_stop else trip.dropoff_lng,
            "address": trip.stop_address if to_stop else trip.dropoff_address,
        },
        "driver": driver,
        "position": position,
        "started_at": trip.started_at.isoformat() if trip.started_at else None,
        "completed_at": trip.completed_at.isoformat() if trip.completed_at else None,
    }


def assert_rider_or_driver(user: User) -> None:
    if user.role not in (UserRole.RIDER, UserRole.DRIVER):
        raise PermissionDeniedError("Không có quyền")
