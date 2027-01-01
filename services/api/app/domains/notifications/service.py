import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import log_event
from app.domains.notifications.constants import CardSupport, DevicePlatform
from app.domains.notifications.models import PushToken
from app.domains.users.models import User
from app.integrations.push import PLAIN, PushNotReady, PushResult, PushStyle, get_push
from app.websocket.connection_manager import manager
from app.websocket.events import ServerEvent, server_message

logger = logging.getLogger("goan.notifications")

PushOutcome = Literal["sent", "gone", "down", "refused", "unsure"]
CARD_EVENTS = {
    ServerEvent.TRIP_MATCHED,
    ServerEvent.TRIP_STATUS_CHANGED,
    ServerEvent.TRIP_COMPLETED,
}


async def notify_user(user_id: uuid.UUID | str, event: ServerEvent, **payload: Any) -> None:
    try:
        await manager.send_to_user(user_id, server_message(event, **payload))
        if event is not ServerEvent.DRIVER_LOCATION:
            log_event(logger, "notify", user_id=str(user_id), event=event.value)
    except Exception:
        logger.warning("notify failed user=%s event=%s", user_id, event.value, exc_info=True)
    if event in CARD_EVENTS and payload.get("trip_id"):
        from app.domains.trips import live_card

        await live_card.changed_soon(payload["trip_id"])


async def notify_users(
    user_ids: Sequence[uuid.UUID | str], event: ServerEvent, **payload: Any
) -> None:
    for user_id in user_ids:
        await notify_user(user_id, event, **payload)


async def register_push_token(
    db: AsyncSession,
    user: User,
    *,
    token: str,
    platform: DevicePlatform,
    card: CardSupport | None = None,
    login: str | None = None,
) -> PushToken:
    row = (await db.execute(select(PushToken).where(PushToken.token == token))).scalar_one_or_none()
    if row is None:
        row = PushToken(user_id=user.id, token=token, platform=platform)
        db.add(row)
    row.user_id = user.id
    row.platform = platform
    row.card = card.value if card else None
    row.login = login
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


async def forget_login(db: AsyncSession, user_id: uuid.UUID, login: str) -> None:
    from app.domains.trips import live_card

    await db.execute(
        update(PushToken)
        .where(PushToken.user_id == user_id, PushToken.login == login)
        .values(is_active=False)
    )
    await db.commit()
    await live_card.forget_login(db, user_id, login)


async def drop_tokens(db: AsyncSession, user_id: uuid.UUID, tokens: Sequence[str]) -> None:
    await db.execute(
        update(PushToken)
        .where(PushToken.user_id == user_id, PushToken.token.in_(tokens))
        .values(is_active=False)
    )
    await db.commit()
    log_event(logger, "push_tokens_revoked", count=len(tokens), user_id=str(user_id))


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


async def run_soon(work: Callable[[], Awaitable[Any]], what: str, delay: float = 0) -> None:
    async def run() -> None:
        try:
            await work()
        except Exception:
            logger.warning("%s failed", what, exc_info=True)

    async def later() -> None:
        await asyncio.sleep(delay)
        await run()

    if not _background_push:
        await run()
        return
    task = asyncio.create_task(later())
    _push_tasks.add(task)
    task.add_done_callback(_push_tasks.discard)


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

        async with _push_slots, SessionFactory() as session:
            await send_push(session, user_id, title=title, body=body, data=data)

    await run_soon(run, f"background push user={user_id}")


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
    groups = [(rows, PLAIN)]
    delivered, unsure = 0, False
    trip_id = (data or {}).get("trip_id")
    if trip_id and (data or {}).get("type") == "trip_status" and any(row.card for row in rows):
        from app.domains.trips import live_card

        told = await live_card.announce(trip_id, rows)
        swap = [row for row in rows if row.card == CardSupport.REPLACE]
        groups = [
            ([row for row in rows if row not in swap], PLAIN),
            (swap, PushStyle(tag=live_card.tag_of(trip_id))),
        ]
        if told and (told.delivered or told.unsure):
            delivered, unsure = told.delivered, told.unsure
            groups = [([row for row in rows if not row.card], PLAIN)]
    for group, style in groups:
        if not group:
            continue
        try:
            result = await send_to(group, title=title, body=body, data=data, style=style)
        except Exception as exc:
            logger.warning("push failed user=%s", user_id, exc_info=True)
            if delivered:
                break
            return "down" if isinstance(exc, PushNotReady) else "unsure", 0
        bad = set(result.invalid_tokens)
        for row in group:
            if row.token in bad:
                row.is_active = False
            else:
                row.last_used_at = datetime.now(timezone.utc)
        await db.commit()
        if bad:
            log_event(logger, "push_tokens_revoked", count=len(bad), user_id=str(user_id))
        delivered += result.delivered
        unsure = unsure or result.unsure
    log_event(logger, "push_delivered", user_id=str(user_id), count=delivered)
    if delivered:
        return "sent", delivered
    if unsure:
        return "unsure", 0
    return "refused" if any(row.is_active for row in rows) else "gone", 0


async def send_to(
    rows: Sequence[PushToken],
    *,
    title: str,
    body: str,
    data: dict[str, str] | None = None,
    style: PushStyle = PLAIN,
) -> PushResult:
    return await get_push().send(
        [row.token for row in rows], title=title, body=body, data=data, style=style
    )
