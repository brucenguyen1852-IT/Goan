from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import UserRole, UserStatus
from app.core.exceptions import AppError
from app.core.logging import log_event
from app.domains.auth import email_login
from app.domains.notifications import service as notifications
from app.domains.users.models import User
from app.integrations import email as mailer
from app.redis_client import get_redis

logger = logging.getLogger("goan.users.reminders")

STOP_LINE = "Không muốn nhận nhắc này nữa: mở app GoAn, mục Xe của tôi, xoá ngày hạn đăng kiểm."


def vietnam_today() -> date:
    return (datetime.now(timezone.utc) + timedelta(hours=7)).date()


def _stage(days_left: int) -> int | None:
    return min((d for d in settings.INSPECTION_REMIND_DAYS if days_left <= d), default=None)


def _words(due: date, days_left: int) -> tuple[str, str]:
    when = (
        "hôm nay" if days_left == 0 else "ngày mai" if days_left == 1 else f"còn {days_left} ngày"
    )
    return (
        f"Xe của bạn hết hạn đăng kiểm {when}",
        f"Hạn đăng kiểm là {due:%d/%m/%Y}. Bận thì để tài xế GoAn đưa xe đi rồi trả về tận chỗ.",
    )


async def _send(db: AsyncSession, user: User, due: date, days_left: int) -> bool:
    title, body = _words(due, days_left)
    if await notifications.send_push(
        db, user.id, title=title, body=body, data={"type": "inspection_due"}
    ):
        return True
    if not user.login_email or not mailer.configured():
        return False
    redis = get_redis()
    key = f"email:inspection:{datetime.now(timezone.utc):%Y%m%d}"
    sent = await redis.incr(key)
    if sent == 1:
        await redis.expire(key, 2 * 86400)
    if sent > settings.INSPECTION_EMAILS_PER_DAY:
        return False
    try:
        await email_login.consume_daily_budget(redis)
        await mailer.send_note(
            user.login_email, title, f"{body}\n\nMở app GoAn, chọn Đưa xe đi việc.\n\n{STOP_LINE}"
        )
    except (AppError, mailer.EmailError):
        return False
    return True


async def remind_inspections(db: AsyncSession) -> int:
    today = vietnam_today()
    last = today + timedelta(days=max(settings.INSPECTION_REMIND_DAYS))
    ids = list(
        await db.scalars(
            select(User.id)
            .where(
                User.role == UserRole.RIDER,
                User.status == UserStatus.ACTIVE,
                User.inspection_due.between(today, last),
            )
            .order_by(User.inspection_due)
        )
    )
    sent = 0
    for user_id in ids:
        user = await db.get(User, user_id)
        if user is None or user.inspection_due is None:
            continue
        due = user.inspection_due
        days_left = (due - today).days
        stage = _stage(days_left)
        if stage is None or (
            user.inspection_reminded is not None and user.inspection_reminded <= stage
        ):
            continue
        if await _send(db, user, due, days_left):
            user.inspection_reminded = stage
            await db.commit()
            sent += 1
    log_event(logger, "inspection_reminders", sent=sent)
    return sent
