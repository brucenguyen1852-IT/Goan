import base64
import hashlib
import hmac
import logging
import time
import uuid
from collections.abc import Awaitable
from typing import Any, cast

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import (
    AppError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitedError,
)
from app.core.logging import log_event
from app.domains.calls.schemas import CallOut, IceServer
from app.domains.chat import service as chat_service
from app.domains.chat.constants import MessageKind
from app.domains.notifications import service as notifications
from app.domains.trips.models import Trip
from app.domains.trips.service import ACTIVE_TRIP_STATUSES
from app.domains.users.models import User
from app.redis_client import CALL_KEY, CALL_LOGGED_KEY, CALL_QUOTA_KEY, CALL_TRIP_KEY, CALL_USER_KEY
from app.websocket.events import ServerEvent

logger = logging.getLogger("goan.calls")

_TTL = 2 * 3600


async def _load(redis: Redis, call_id: uuid.UUID | str) -> dict[str, str] | None:
    data = await cast(
        Awaitable[dict[str, str]], redis.hgetall(CALL_KEY.format(call_id=str(call_id)))
    )
    return data or None


async def _put(redis: Redis, call_id: str, field: str, value: str) -> None:
    await cast(Awaitable[int], redis.hset(CALL_KEY.format(call_id=call_id), field, value))


def _status(call: dict[str, str]) -> str:
    if call.get("ended_at"):
        return "ended"
    if call.get("answered_at"):
        return "active"
    return "ringing"


def _rang_out(call: dict[str, str]) -> bool:
    age = time.time() - float(call["created_at"])
    return _status(call) == "ringing" and age > settings.CALL_RING_SECONDS


def ice_servers(user_id: uuid.UUID, host: str) -> list[IceServer]:
    if not settings.TURN_SECRET:
        return []
    host = settings.TURN_HOST or host
    username = f"{int(time.time()) + _TTL}:{hashlib.sha256(user_id.bytes).hexdigest()[:16]}"
    digest = hmac.new(settings.TURN_SECRET.encode(), username.encode(), hashlib.sha1).digest()
    base = f"{host}:{settings.TURN_PORT}"
    return [
        IceServer(urls=[f"stun:{base}"]),
        IceServer(
            urls=[f"turn:{base}?transport=udp", f"turn:{base}?transport=tcp"],
            username=username,
            credential=base64.b64encode(digest).decode(),
        ),
    ]


async def _out(db: AsyncSession, call: dict[str, str], me: uuid.UUID, host: str) -> CallOut:
    caller = call["caller_id"] == str(me)
    peer = await db.get(User, uuid.UUID(call["callee_id"] if caller else call["caller_id"]))
    return CallOut(
        id=uuid.UUID(call["id"]),
        trip_id=uuid.UUID(call["trip_id"]) if call.get("trip_id") else None,
        video=bool(call.get("video")),
        status=_status(call),
        role="caller" if caller else "callee",
        peer_name=peer.full_name if peer else None,
        offer=call.get("offer"),
        answer=call.get("answer"),
        end_reason=call.get("end_reason"),
        ring_seconds=settings.CALL_RING_SECONDS,
        ice_servers=ice_servers(me, host),
    )


async def _tell(call: dict[str, str], *user_ids: str) -> None:
    await notifications.notify_users(
        list(user_ids), ServerEvent.CALL_UPDATE, call_id=call["id"], status=_status(call)
    )


def _room(call: dict[str, str]) -> str:
    return call.get("trip_id") or call.get("application_id", "")


async def _current(redis: Redis, room: uuid.UUID) -> dict[str, str] | None:
    key = CALL_TRIP_KEY.format(trip_id=room)
    call_id = await redis.get(key)
    call = await _load(redis, call_id) if call_id else None
    if call and _status(call) != "ended":
        return call
    await redis.delete(key)
    return None


async def _ring(
    redis: Redis, room: uuid.UUID, caller_id: uuid.UUID, callee_id: uuid.UUID, **extra: str
) -> dict[str, str] | None:
    quota_key = CALL_QUOTA_KEY.format(trip_id=room, user_id=caller_id)
    count = await redis.incr(quota_key)
    if count == 1:
        await redis.expire(quota_key, 600)
    if count > settings.CALL_MAX_PER_10_MINUTES:
        raise RateLimitedError("Bạn đã gọi nhiều lần liên tiếp. Nhắn tin hoặc thử lại sau ít phút.")

    call = {
        "id": str(uuid.uuid4()),
        "caller_id": str(caller_id),
        "callee_id": str(callee_id),
        "created_at": str(time.time()),
        **extra,
    }
    key = CALL_KEY.format(call_id=call["id"])
    await cast(Awaitable[int], redis.hset(key, mapping=cast(dict[Any, Any], call)))
    await redis.expire(key, _TTL)
    if not await redis.set(CALL_TRIP_KEY.format(trip_id=room), call["id"], nx=True, ex=_TTL):
        await redis.delete(key)
        return None
    await redis.set(
        CALL_USER_KEY.format(user_id=callee_id), call["id"], ex=settings.CALL_RING_SECONDS + 5
    )
    await notifications.notify_user(callee_id, ServerEvent.CALL_INCOMING, call_id=call["id"])
    log_event(logger, "call_started", call_id=call["id"], room=str(room))
    return call


async def start(
    db: AsyncSession, redis: Redis, trip: Trip | None, user: User, host: str
) -> CallOut:
    if trip is None or user.id not in {trip.rider_id, trip.driver_id}:
        raise PermissionDeniedError("Bạn không ở trong chuyến này")
    if trip.driver_id is None or trip.status not in ACTIVE_TRIP_STATUSES:
        raise ConflictError("Chỉ gọi được khi chuyến đang diễn ra")
    callee_id = trip.driver_id if user.id == trip.rider_id else trip.rider_id

    current = await _current(redis, trip.id)
    if current:
        if (
            _status(current) == "ringing"
            and not _rang_out(current)
            and current["callee_id"] == str(user.id)
        ):
            return await _out(db, current, user.id, host)
        await _finish(db, redis, current, "replaced")

    call = await _ring(redis, trip.id, user.id, callee_id, trip_id=str(trip.id))
    if call is None:
        raced = await _current(redis, trip.id)
        if raced is None or raced["callee_id"] != str(user.id):
            raise ConflictError("Cuộc gọi đang được nối, thử lại sau vài giây")
        return await _out(db, raced, user.id, host)
    who = "Khách" if user.id == trip.rider_id else "Tài xế"
    await notifications.push_soon(
        db,
        callee_id,
        title=f"{who} đang gọi cho bạn",
        body="Chạm để nghe máy trong app GoAn.",
        data={"type": "call", "trip_id": str(trip.id), "call_id": call["id"]},
    )
    return await _out(db, call, user.id, host)


async def video_to_driver(
    db: AsyncSession,
    redis: Redis,
    application_id: uuid.UUID,
    driver_id: uuid.UUID,
    staff_id: uuid.UUID,
    host: str,
) -> CallOut:
    current = await _current(redis, application_id)
    if current:
        quiet = time.time() - float(current.get("seen_at") or current["created_at"])
        if current["caller_id"] != str(staff_id) and quiet < settings.CALL_RING_SECONDS:
            raise ConflictError("Nhân viên khác đang gọi tài xế này")
        await _finish(db, redis, current, "replaced")
    call = await _ring(
        redis, application_id, staff_id, driver_id, application_id=str(application_id), video="1"
    )
    if call is None:
        raise ConflictError("Cuộc gọi đang được nối, thử lại sau vài giây")
    await notifications.push_soon(
        db,
        driver_id,
        title="GoAn đang gọi video cho bạn",
        body="Chạm để nghe máy. Chuẩn bị sẵn CCCD và bằng lái bản gốc.",
        data={"type": "video_call", "call_id": call["id"]},
    )
    return await _out(db, call, staff_id, host)


async def _member_call(redis: Redis, call_id: uuid.UUID, me: uuid.UUID) -> dict[str, str]:
    call = await _load(redis, call_id)
    if call is None or str(me) not in {call["caller_id"], call["callee_id"]}:
        raise NotFoundError("Cuộc gọi không còn nữa")
    return call


async def get(
    db: AsyncSession, redis: Redis, call_id: uuid.UUID, me: uuid.UUID, host: str
) -> CallOut:
    call = await _member_call(redis, call_id, me)
    if _rang_out(call):
        call = await _finish(db, redis, call, "missed")
    elif call.get("video") and call["caller_id"] == str(me) and _status(call) != "ended":
        await _put(redis, call["id"], "seen_at", str(time.time()))
    return await _out(db, call, me, host)


async def incoming(
    db: AsyncSession, redis: Redis, user: User, host: str, video: bool
) -> CallOut | None:
    call_id = await redis.get(CALL_USER_KEY.format(user_id=user.id))
    call = await _load(redis, call_id) if call_id else None
    if call is None or call["callee_id"] != str(user.id) or _status(call) != "ringing":
        return None
    if _rang_out(call):
        await _finish(db, redis, call, "missed")
        return None
    if call.get("video") and not video:
        return None
    return await _out(db, call, user.id, host)


async def answer(
    db: AsyncSession, redis: Redis, call_id: uuid.UUID, user: User, host: str
) -> CallOut:
    call = await _member_call(redis, call_id, user.id)
    if call["callee_id"] != str(user.id):
        raise PermissionDeniedError("Chỉ người được gọi mới nghe máy được")
    if _rang_out(call):
        call = await _finish(db, redis, call, "missed")
    if _status(call) == "ended":
        raise ConflictError("Cuộc gọi đã kết thúc")
    if not call.get("answered_at"):
        call["answered_at"] = str(time.time())
        await _put(redis, call["id"], "answered_at", call["answered_at"])
        await _tell(call, call["caller_id"])
    return await _out(db, call, user.id, host)


async def set_sdp(redis: Redis, call_id: uuid.UUID, me: uuid.UUID, sdp: str) -> None:
    call = await _member_call(redis, call_id, me)
    if _status(call) == "ended":
        raise ConflictError("Cuộc gọi đã kết thúc")
    caller = call["caller_id"] == str(me)
    if not caller and _status(call) != "active":
        raise AppError("Chưa nghe máy")
    await _put(redis, call["id"], "offer" if caller else "answer", sdp)
    await _tell(call, call["callee_id"] if caller else call["caller_id"])


async def end(
    db: AsyncSession, redis: Redis, call_id: uuid.UUID, me: uuid.UUID, failed: bool
) -> None:
    call = await _member_call(redis, call_id, me)
    if _status(call) == "active":
        reason = "failed" if failed else "hangup"
    elif failed:
        reason = "failed"
    else:
        reason = "cancelled" if call["caller_id"] == str(me) else "declined"
    await _finish(db, redis, call, "missed" if _rang_out(call) else reason)


async def _finish(
    db: AsyncSession, redis: Redis, call: dict[str, str], reason: str
) -> dict[str, str]:
    first = await redis.set(CALL_LOGGED_KEY.format(call_id=call["id"]), "1", nx=True, ex=_TTL)
    if not first:
        return await _load(redis, call["id"]) or call
    talked = int(time.time() - float(call["answered_at"])) if call.get("answered_at") else 0
    call = {**call, "end_reason": reason, "ended_at": str(time.time())}
    await _put(redis, call["id"], "end_reason", reason)
    await _put(redis, call["id"], "ended_at", call["ended_at"])
    await cast(Awaitable[int], redis.hdel(CALL_KEY.format(call_id=call["id"]), "offer", "answer"))
    call.pop("offer", None)
    call.pop("answer", None)
    room_key = CALL_TRIP_KEY.format(trip_id=_room(call))
    if await redis.get(room_key) == call["id"]:
        await redis.delete(room_key)
    await _tell(call, call["caller_id"], call["callee_id"])
    if reason != "replaced" and call.get("trip_id"):
        await _write_log(db, call, reason, talked)
    log_event(logger, "call_ended", call_id=call["id"], room=_room(call), reason=reason, sec=talked)
    return call


async def _write_log(db: AsyncSession, call: dict[str, str], reason: str, talked: int) -> None:
    if reason == "hangup":
        body = f"Cuộc gọi thoại, {talked // 60} phút {talked % 60:02d} giây"
    elif reason == "failed":
        body = "Cuộc gọi thoại không nối được"
    elif reason == "declined":
        body = "Cuộc gọi thoại bị từ chối"
    else:
        body = "Cuộc gọi nhỡ"
    trip = await db.get(Trip, uuid.UUID(call["trip_id"]))
    caller = await db.get(User, uuid.UUID(call["caller_id"]))
    if trip is None or trip.driver_id is None or caller is None:
        return
    try:
        conversation = await chat_service.get_or_create_trip_conversation(
            db, trip_id=trip.id, rider_id=trip.rider_id, driver_id=trip.driver_id
        )
        kwargs: dict[str, Any] = {"client_msg_id": f"call:{call['id']}"}
        await chat_service.send_message(
            db, conversation, body=body, sender_user=caller, kind=MessageKind.SYSTEM, **kwargs
        )
    except AppError:
        logger.warning("call log skipped call=%s", call["id"])
