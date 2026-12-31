import asyncio
import logging
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import log_event
from app.domains.notifications.constants import DevicePlatform
from app.domains.notifications.models import PushToken
from app.domains.users.models import User
from app.integrations.push import PushNotReady, get_push
from app.websocket.connection_manager import manager
from app.websocket.events import ServerEvent, server_message

logger = logging.getLogger("goan.notifications")

PushOutcome = Literal["sent", "gone", "down", "refused", "unsure"]


async def notify_user(user_id: uuid.UUID | str, event: ServerEvent, **payload: Any) -> None:
    try:
        await manager.send_to_user(user_id, server_message(event, **payload))
        if event is not ServerEvent.DRIVER_LOCATION:
            log_event(logger, "notify", user_id=str(user_id), event=event.value)
    except Exception:
        logger.warning("notify failed user=%s event=%s", user_id, event.value, exc_info=True)


async def notify_users(
    user_ids: Sequence[uuid.UUID | str], event: ServerEvent, **payload: Any
) -> None:
    for user_id in user_ids:
        await notify_user(user_id, event, **payload)


async def register_push_token(
    db: AsyncSession, user: User, *, token: str, platform: DevicePlatform
) -> PushToken:
    row = (await db.execute(select(PushToken).where(PushToken.token == token))).scalar_one_or_none()
    if row is None:
        row = PushToken(user_id=user.id, token=token, platform=platform)
        db.add(row)
    row.user_id = user.id
    row.platform = platform
    row.is_active = True
    row.last_used_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return row


async def revoke_push_token(db: AsyncSession, user_id: uuid.UUID, token: str) -> None:
    row = await db.scalar(
        select(PushToken).where(PushToken.token == token, PushToken.user_id == user_id)
    )
    if row is not None:
        row.is_active = False
        await db.commit()


async def active_tokens(db: AsyncSession, user_id: uuid.UUID) -> list[PushToken]:
    return list(
        (
            await db.execute(
                select(PushToken).where(PushToken.user_id == user_id, PushToken.is_active.is_(True))
            )
        )
        .scalars()
        .all()
    )


_background_push = False
_push_slots = asyncio.Semaphore(20)
_push_tasks: set[asyncio.Task] = set()


def enable_background_push(on: bool) -> None:
    global _background_push
    _background_push = on


async def push_soon(
    db: AsyncSession,
    user_id: uuid.UUID | str,
    *,
    title: str,
    body: str,
    data: dict[str, str] | None = None,
) -> None:
    if not _background_push:
        await send_push(db, user_id, title=title, body=body, data=data)
        return

    async def run() -> None:
        from app.database import SessionFactory

        try:
            async with _push_slots, SessionFactory() as session:
                await send_push(session, user_id, title=title, body=body, data=data)
        except Exception:
            logger.warning("background push failed user=%s", user_id, exc_info=True)

    task = asyncio.create_task(run())
    _push_tasks.add(task)
    task.add_done_callback(_push_tasks.discard)


async def send_push(
    db: AsyncSession,
    user_id: uuid.UUID | str,
    *,
    title: str,
    body: str,
    data: dict[str, str] | None = None,
) -> int:
    return (await push_outcome(db, user_id, title=title, body=body, data=data))[1]


async def push_outcome(
    db: AsyncSession,
    user_id: uuid.UUID | str,
    *,
    title: str,
    body: str,
    data: dict[str, str] | None = None,
) -> tuple[PushOutcome, int]:
    rows = await active_tokens(db, uuid.UUID(str(user_id)))
    if not rows:
        return "gone", 0
    await db.commit()
    try:
        ket_qua = await get_push().send([r.token for r in rows], title=title, body=body, data=data)
    except Exception as exc:
        logger.warning("push failed user=%s", user_id, exc_info=True)
        return "down" if isinstance(exc, PushNotReady) else "unsure", 0
    if ket_qua.invalid_tokens:
        hong = set(ket_qua.invalid_tokens)
        for row in rows:
            if row.token in hong:
                row.is_active = False
        await db.commit()
        log_event(logger, "push_tokens_revoked", count=len(hong), user_id=str(user_id))
    for row in rows:
        if row.token not in set(ket_qua.invalid_tokens):
            row.last_used_at = datetime.now(timezone.utc)
    await db.commit()
    log_event(logger, "push_delivered", user_id=str(user_id), count=ket_qua.delivered)
    if ket_qua.delivered:
        return "sent", ket_qua.delivered
    if ket_qua.unsure:
        return "unsure", 0
    return "refused" if any(row.is_active for row in rows) else "gone", 0
