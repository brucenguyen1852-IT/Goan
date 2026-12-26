import contextlib
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ConflictError, PermissionDeniedError
from app.core.logging import log_event
from app.core.security import encrypt_national_id
from app.domains.users.models import User
from app.domains.wallets.models import WalletLink
from app.integrations import zalopay

logger = logging.getLogger("goan.wallets")


async def start_link(db: AsyncSession, user: User) -> str:
    if not zalopay.configured():
        raise ConflictError("GoAn chưa mở thanh toán bằng ZaloPay")
    link = await db.get(WalletLink, user.id)
    if link is not None and link.status == "linked":
        raise ConflictError("Tài khoản đã liên kết ZaloPay")
    # ZaloPay buộc mã mở đầu bằng ngày theo giờ Việt Nam.
    day = (datetime.now(timezone.utc) + timedelta(hours=7)).strftime("%y%m%d")
    trans_id = f"{day}_{uuid.uuid4().hex[:20]}"
    url = await zalopay.bind(trans_id, str(user.id))
    if link is None:
        link = WalletLink(user_id=user.id, app_trans_id=trans_id)
        db.add(link)
    link.app_trans_id, link.status, link.binding_id = trans_id, "pending", None
    await db.commit()
    return url


async def refresh(db: AsyncSession, link: WalletLink) -> None:
    """Hỏi thẳng ZaloPay trạng thái thật. Không tin nội dung callback hay lời app nói."""
    a = await zalopay.query(link.app_trans_id)
    if a is None:
        return
    if a.status == zalopay.CONFIRMED and a.pay_token:
        link.status = "linked"
        link.binding_id = a.binding_id
        link.pay_token_encrypted = encrypt_national_id(a.pay_token)
        link.masked_phone = a.masked_phone
    elif a.status in zalopay.CANCELLED:
        link.status, link.pay_token_encrypted, link.binding_id = "none", None, None
    await db.commit()
    log_event(logger, "wallet_link_updated", user_id=str(link.user_id), status=link.status)


async def current_link(db: AsyncSession, user_id: uuid.UUID) -> WalletLink | None:
    link = await db.get(WalletLink, user_id)
    if link is not None and link.status == "pending" and zalopay.configured():
        # Callback có thể không tới. ZaloPay bận thì vẫn mở được trang thanh toán.
        with contextlib.suppress(AppError):
            await refresh(db, link)
    return link


async def handle_callback(db: AsyncSession, data: str, mac: str) -> None:
    if not zalopay.callback_is_genuine(data, mac):
        raise PermissionDeniedError("Sai chữ ký ZaloPay")
    trans_id = str(json.loads(data).get("app_trans_id") or "")
    link = await db.scalar(select(WalletLink).where(WalletLink.app_trans_id == trans_id))
    if link is not None:
        await refresh(db, link)


async def unlink(db: AsyncSession, user: User) -> None:
    link = await db.get(WalletLink, user.id)
    if link is None:
        return
    # Huỷ bên ZaloPay trước: xoá ở mình mà bên kia còn hiệu lực thì khách tưởng đã huỷ.
    if link.status == "linked" and link.binding_id:
        await zalopay.unbind(str(user.id), link.binding_id)
    await db.delete(link)
    await db.commit()
