import asyncio
import contextlib
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from fastapi.websockets import WebSocketState

from app.core.constants import UserRole, UserStatus
from app.core.exceptions import AppError
from app.core.logging import log_event
from app.core.security import decode_token
from app.database import SessionFactory
from app.deps import STAFF_ROLE
from app.domains.auth import tokens as token_store
from app.domains.chat.models import Conversation
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.matching import service as matching_service
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from app.domains.users import repository as users_repo
from app.domains.users import service as users_service
from app.domains.users.models import User
from app.domains.users.schemas import LocationUpdate
from app.redis_client import get_redis
from app.websocket.connection_manager import manager
from app.websocket.events import ClientEvent, ServerEvent, server_message
from app.websocket.ops_fleet import broadcaster

logger = logging.getLogger("goan.ws")

router = APIRouter()

FLEET_RECHECK_SECONDS = 20


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(...)) -> None:
    try:
        payload = decode_token(token)
    except AppError:
        await websocket.close(code=4401)
        return

    if payload.get("role") == STAFF_ROLE:
        await websocket.close(code=4403)
        return
    user_id = uuid.UUID(payload["sub"])
    role = UserRole(payload["role"])
    async with SessionFactory() as db:
        user = await db.get(User, user_id)
        if user is None or user.status is UserStatus.BANNED:
            await websocket.close(code=4403)
            return
    await manager.connect(user_id, websocket)
    try:
        while True:
            remaining = payload.get("exp", 0) - int(datetime.now(timezone.utc).timestamp())
            if remaining <= 0:
                await websocket.send_json(server_message(ServerEvent.AUTH_EXPIRED))
                await websocket.close(code=4401)
                break
            try:
                message = await asyncio.wait_for(websocket.receive_json(), remaining)
            except TimeoutError:
                continue
            await _handle_message(user_id, role, message, websocket)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("ws handler error")
        with contextlib.suppress(Exception):
            await websocket.close(code=1011)
    finally:
        await manager.disconnect(user_id, websocket)


async def _handle_message(
    user_id: uuid.UUID, role: UserRole, message: dict, websocket: WebSocket
) -> None:
    msg_type = message.get("type")

    if role is UserRole.DRIVER:
        await users_service.mark_seen(get_redis(), user_id)

    if msg_type == ClientEvent.PING.value:
        await websocket.send_json(server_message(ServerEvent.PONG))
        return

    if msg_type == ClientEvent.CHAT_TYPING.value:
        conversation_id = message.get("conversation_id")
        if not conversation_id:
            return
        async with SessionFactory() as db:
            conversation = await db.get(Conversation, uuid.UUID(str(conversation_id)))
            if conversation is None:
                return
            if not any(m.user_id == user_id and m.left_at is None for m in conversation.members):
                return
            members = [
                m.user_id
                for m in conversation.members
                if m.left_at is None and m.user_id and m.user_id != user_id
            ]
        for member_id in members:
            await manager.send_to_user(
                member_id,
                server_message(
                    ServerEvent.CHAT_TYPING,
                    conversation_id=str(conversation_id),
                    user_id=str(user_id),
                ),
            )
        return

    if msg_type == ClientEvent.LOCATION_UPDATE.value and role is UserRole.DRIVER:
        spot = LocationUpdate.model_validate(message)
        lat, lng = spot.lat, spot.lng
        async with SessionFactory() as db:
            profile = await users_repo.get_driver_profile_by_user(db, user_id)
            if profile is None:
                return
            await users_service.update_location(db, get_redis(), profile, lat, lng)
            trip_id = message.get("trip_id")
            if trip_id:
                trip = await trips_repo.get_trip(db, uuid.UUID(trip_id))
                driver = await db.get(User, user_id)
                if trip is not None and driver is not None:
                    with contextlib.suppress(AppError):
                        await trips_service.record_gps_ping(db, trip, driver, lat, lng, None)
        return

    if msg_type == ClientEvent.TRIP_OFFER_RESPONSE.value and role is UserRole.DRIVER:
        trip_id = uuid.UUID(message["trip_id"])
        if not message.get("accept"):
            await matching_service.decline_offer(get_redis(), trip_id, user_id)
            return
        async with SessionFactory() as db:
            trip = await trips_repo.get_trip(db, trip_id)
            if trip is None:
                return
            try:
                await matching_service.accept_offer(db, get_redis(), trip, user_id)
            except AppError as exc:
                await websocket.send_json(
                    server_message(ServerEvent.ERROR, code=exc.code, message=exc.message)
                )
        return

    log_event(logger, "ws_unknown_message", user_id=str(user_id), msg_type=str(msg_type))


async def _may_watch_fleet(staff_id: uuid.UUID, stamp: str | None, family: str) -> bool:
    async with SessionFactory() as db:
        staff = await db.get(StaffUser, staff_id)
        return (
            staff is not None
            and staff.is_active
            and stamp == iam_service.session_stamp(staff)
            and iam_service.has_permission(staff, "ops:fleet:read")
            and not await token_store.is_family_revoked(get_redis(), family)
        )


@router.websocket("/ws/ops/fleet")
async def ops_fleet_socket(websocket: WebSocket, token: str = Query(...)) -> None:
    try:
        payload = decode_token(token)
    except AppError:
        await websocket.close(code=4401)
        return

    if payload.get("role") != STAFF_ROLE:
        await websocket.close(code=4403)
        return

    staff_id = uuid.UUID(payload["sub"])
    stamp, family = payload.get("stamp"), payload.get("fam", "")
    if not await _may_watch_fleet(staff_id, stamp, family):
        await websocket.close(code=4403)
        return

    await websocket.accept()
    await broadcaster.subscribe(websocket, staff_id)
    try:
        while True:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(websocket.receive_text(), FLEET_RECHECK_SECONDS)
            if not await _may_watch_fleet(staff_id, stamp, family):
                await broadcaster.unsubscribe(websocket)
                await websocket.close(code=4403)
                break
    except WebSocketDisconnect:
        pass
    except Exception:
        if websocket.application_state is WebSocketState.CONNECTED:
            logger.exception("ops fleet ws error")
    finally:
        await broadcaster.unsubscribe(websocket)
