"""Gọi thoại trong app giữa khách và tài xế của một chuyến.

Âm thanh đi thẳng giữa hai máy bằng WebRTC (hoặc qua máy chủ TURN khi nhà mạng chặn nối thẳng).
Ở đây chỉ lo ba việc: ai được gọi ai, chuông, và chuyển lời chào nối (SDP) giữa hai máy.

Trạng thái nằm ở Redis vì cuộc gọi chỉ sống vài phút. Thứ cần giữ lâu là "có gọi hay không, bao
lâu" thì ghi thành tin hệ thống trong hội thoại chuyến. KHÔNG ghi âm.

Mỗi mốc là một trường riêng của hash và chỉ ghi thêm, nên hai máy cùng bấm một lúc không đè nhau;
đã có `ended_at` thì cuộc gọi kết thúc, bất kể trường khác.
"""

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
    """Địa chỉ TURN kèm mật khẩu dùng một buổi, ký bằng khoá chung với coturn.

    Không phát mật khẩu cố định: nằm trong app là ai cũng lấy ra được để dùng ké băng thông.
    """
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


async def _out(db: AsyncSession, call: dict[str, str], user: User, host: str) -> CallOut:
    caller = call["caller_id"] == str(user.id)
    peer = await db.get(User, uuid.UUID(call["callee_id"] if caller else call["caller_id"]))
    return CallOut(
        id=uuid.UUID(call["id"]),
        trip_id=uuid.UUID(call["trip_id"]),
        status=_status(call),
        role="caller" if caller else "callee",
        peer_name=peer.full_name if peer else None,
        offer=call.get("offer"),
        answer=call.get("answer"),
        end_reason=call.get("end_reason"),
        ring_seconds=settings.CALL_RING_SECONDS,
        ice_servers=ice_servers(user.id, host),
    )


async def _tell(call: dict[str, str], *user_ids: str) -> None:
    """Báo "có thay đổi, hỏi lại đi" chứ không gửi kèm nội dung: mất một tin thì lần hỏi sau vẫn đủ."""
    await notifications.notify_users(
        list(user_ids), ServerEvent.CALL_UPDATE, call_id=call["id"], status=_status(call)
    )


async def start(
    db: AsyncSession, redis: Redis, trip: Trip | None, user: User, host: str
) -> CallOut:
    if trip is None or user.id not in {trip.rider_id, trip.driver_id}:
        raise PermissionDeniedError("Bạn không ở trong chuyến này")
    # Cùng luật với số điện thoại: hết chuyến là hết đường gọi.
    if trip.driver_id is None or trip.status not in ACTIVE_TRIP_STATUSES:
        raise ConflictError("Chỉ gọi được khi chuyến đang diễn ra")
    callee_id = trip.driver_id if user.id == trip.rider_id else trip.rider_id

    trip_key = CALL_TRIP_KEY.format(trip_id=trip.id)
    current_id = await redis.get(trip_key)
    current = await _load(redis, current_id) if current_id else None
    if current and _status(current) != "ended":
        # Hai bên bấm gọi cùng lúc: người bấm sau thấy cuộc gọi đang tới, không tạo cuộc thứ hai.
        if (
            _status(current) == "ringing"
            and not _rang_out(current)
            and current["callee_id"] == str(user.id)
        ):
            return await _out(db, current, user, host)
        # Còn lại là app vừa bị tắt giữa cuộc: đóng cuộc cũ rồi gọi lại, đừng bắt họ chờ.
        await _finish(db, redis, current, "replaced")
    await redis.delete(trip_key)

    quota_key = CALL_QUOTA_KEY.format(trip_id=trip.id, user_id=user.id)
    count = await redis.incr(quota_key)
    if count == 1:
        await redis.expire(quota_key, 600)
    if count > settings.CALL_MAX_PER_10_MINUTES:
        raise RateLimitedError("Bạn đã gọi nhiều lần liên tiếp. Nhắn tin hoặc thử lại sau ít phút.")

    call_id = str(uuid.uuid4())
    if not await redis.set(trip_key, call_id, nx=True, ex=_TTL):
        # Bên kia vừa gọi sang đúng khoảnh khắc này.
        raced = await _load(redis, await redis.get(trip_key) or "")
        if raced is None or raced["callee_id"] != str(user.id):
            raise ConflictError("Cuộc gọi đang được nối, thử lại sau vài giây")
        return await _out(db, raced, user, host)
    call = {
        "id": call_id,
        "trip_id": str(trip.id),
        "caller_id": str(user.id),
        "callee_id": str(callee_id),
        "created_at": str(time.time()),
    }
    for field, value in call.items():
        await _put(redis, call_id, field, value)
    await redis.expire(CALL_KEY.format(call_id=call_id), _TTL)
    await redis.set(
        CALL_USER_KEY.format(user_id=callee_id), call_id, ex=settings.CALL_RING_SECONDS + 5
    )

    await notifications.notify_user(callee_id, ServerEvent.CALL_INCOMING, call_id=call_id)
    who = "Khách" if user.id == trip.rider_id else "Tài xế"
    await notifications.push_soon(
        db,
        callee_id,
        title=f"{who} đang gọi cho bạn",
        body="Chạm để nghe máy trong app GoAn.",
        data={"type": "call", "trip_id": str(trip.id), "call_id": call_id},
    )
    log_event(logger, "call_started", call_id=call_id, trip_id=str(trip.id))
    return await _out(db, call, user, host)


async def _member_call(redis: Redis, call_id: uuid.UUID, user: User) -> dict[str, str]:
    call = await _load(redis, call_id)
    # Người ngoài nhận đúng câu trả lời của "không tồn tại": đừng để dò ra được ai đang gọi ai.
    if call is None or str(user.id) not in {call["caller_id"], call["callee_id"]}:
        raise NotFoundError("Cuộc gọi không còn nữa")
    return call


async def get(db: AsyncSession, redis: Redis, call_id: uuid.UUID, user: User, host: str) -> CallOut:
    call = await _member_call(redis, call_id, user)
    if _rang_out(call):
        call = await _finish(db, redis, call, "missed")
    return await _out(db, call, user, host)


async def incoming(db: AsyncSession, redis: Redis, user: User, host: str) -> CallOut | None:
    """Cuộc gọi đang đổ chuông tới mình (mở app từ thông báo, hoặc WebSocket không tới)."""
    call_id = await redis.get(CALL_USER_KEY.format(user_id=user.id))
    call = await _load(redis, call_id) if call_id else None
    if call is None or call["callee_id"] != str(user.id) or _status(call) != "ringing":
        return None
    if _rang_out(call):
        await _finish(db, redis, call, "missed")
        return None
    return await _out(db, call, user, host)


async def answer(
    db: AsyncSession, redis: Redis, call_id: uuid.UUID, user: User, host: str
) -> CallOut:
    call = await _member_call(redis, call_id, user)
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
    return await _out(db, call, user, host)


async def set_sdp(redis: Redis, call_id: uuid.UUID, user: User, sdp: str) -> None:
    call = await _member_call(redis, call_id, user)
    if _status(call) == "ended":
        raise ConflictError("Cuộc gọi đã kết thúc")
    caller = call["caller_id"] == str(user.id)
    if not caller and _status(call) != "active":
        raise AppError("Chưa nghe máy")
    await _put(redis, call["id"], "offer" if caller else "answer", sdp)
    await _tell(call, call["callee_id"] if caller else call["caller_id"])


async def end(db: AsyncSession, redis: Redis, call_id: uuid.UUID, user: User, failed: bool) -> None:
    call = await _member_call(redis, call_id, user)
    if _status(call) == "active":
        reason = "failed" if failed else "hangup"
    elif failed:
        reason = "failed"
    else:
        reason = "cancelled" if call["caller_id"] == str(user.id) else "declined"
    await _finish(db, redis, call, "missed" if _rang_out(call) else reason)


async def _finish(
    db: AsyncSession, redis: Redis, call: dict[str, str], reason: str
) -> dict[str, str]:
    """Kết thúc đúng một lần: hai máy cùng gác thì chỉ một dòng nhật ký."""
    first = await redis.set(CALL_LOGGED_KEY.format(call_id=call["id"]), "1", nx=True, ex=_TTL)
    if not first:
        return await _load(redis, call["id"]) or call
    talked = int(time.time() - float(call["answered_at"])) if call.get("answered_at") else 0
    call = {**call, "end_reason": reason, "ended_at": str(time.time())}
    await _put(redis, call["id"], "end_reason", reason)
    await _put(redis, call["id"], "ended_at", call["ended_at"])
    # Địa chỉ mạng của hai máy nằm trong SDP: nối xong là hết việc, không giữ lại.
    await cast(Awaitable[int], redis.hdel(CALL_KEY.format(call_id=call["id"]), "offer", "answer"))
    call.pop("offer", None)
    call.pop("answer", None)
    trip_key = CALL_TRIP_KEY.format(trip_id=call["trip_id"])
    if await redis.get(trip_key) == call["id"]:
        await redis.delete(trip_key)
    await _tell(call, call["caller_id"], call["callee_id"])
    if reason != "replaced":
        await _write_log(db, call, reason, talked)
    log_event(
        logger, "call_ended", call_id=call["id"], trip_id=call["trip_id"], reason=reason, sec=talked
    )
    return call


async def _write_log(db: AsyncSession, call: dict[str, str], reason: str, talked: int) -> None:
    """Một dòng trong hội thoại chuyến, như Zalo/Grab: khiếu nại thì CSKH biết đã gọi hay chưa."""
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
        # Hội thoại đã đóng: cuộc gọi vẫn phải kết thúc bình thường.
        logger.warning("call log skipped call=%s", call["id"])
