from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import DateTime, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from app.config import settings
from app.core.security import decrypt_national_id, encrypt_national_id
from app.core.timeutil import ensure_utc
from app.database import Base, SessionFactory

logger = logging.getLogger("goan.zalo")

SEND_URL = "https://business.openapi.zalo.me/message/template"
TOKEN_URL = "https://oauth.zaloapp.com/v4/oa/access_token"
TOKEN_INVALID = -124
NO_ZALO = frozenset({-108, -110, -118, -139, -140, -141})
REFRESH_BEFORE = timedelta(hours=1)
KEEP_WARM = timedelta(hours=14)
WAIT_TURNS = 18
RETRY_AFTER_SECONDS = 60

_failed_at = float("-inf")


class ZaloError(Exception):
    def __init__(self, reason: str, *, unreachable: bool = False) -> None:
        super().__init__(reason)
        self.unreachable = unreachable


class ZaloCredential(Base):
    __tablename__ = "zalo_credentials"

    app_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    access_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


async def _exchange(refresh_token: str) -> tuple[str, str, datetime]:
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.post(
                TOKEN_URL,
                headers={"secret_key": settings.ZALO_APP_SECRET},
                data={
                    "app_id": settings.ZALO_APP_ID,
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
            )
        body = resp.json()
        access, refresh = body["access_token"], body["refresh_token"]
        lifetime = int(body.get("expires_in") or 90000)
    except httpx.HTTPError as exc:
        raise ZaloError(f"refresh {type(exc).__name__}") from exc
    except (KeyError, TypeError, ValueError) as exc:
        code = body.get("error") if "body" in locals() and isinstance(body, dict) else None
        raise ZaloError(f"refresh code={code}") from exc
    return access, refresh, datetime.now(timezone.utc) + timedelta(seconds=lifetime)


async def store(refresh_token: str) -> None:
    async with SessionFactory() as db:
        await db.get(ZaloCredential, settings.ZALO_APP_ID)
        access, refresh, expires_at = await _exchange(refresh_token)
        await db.merge(
            ZaloCredential(
                app_id=settings.ZALO_APP_ID,
                access_token_encrypted=encrypt_national_id(access),
                refresh_token_encrypted=encrypt_national_id(refresh),
                expires_at=expires_at,
            )
        )
        await db.commit()


async def _load() -> tuple[str, timedelta]:
    async with SessionFactory() as db:
        row = await db.get(ZaloCredential, settings.ZALO_APP_ID)
        if row is None:
            raise ZaloError("chưa có khoá Zalo")
        left = ensure_utc(row.expires_at) - datetime.now(timezone.utc)
        return decrypt_national_id(row.access_token_encrypted), left


async def _refresh(margin: timedelta, rejected: str | None) -> bool:
    async with SessionFactory() as db:
        row = (
            await db.execute(
                select(ZaloCredential)
                .where(ZaloCredential.app_id == settings.ZALO_APP_ID)
                .with_for_update(skip_locked=True)
            )
        ).scalar_one_or_none()
        if row is None:
            return False
        left = ensure_utc(row.expires_at) - datetime.now(timezone.utc)
        if left > margin and decrypt_national_id(row.access_token_encrypted) != rejected:
            return True
        access, refresh, expires_at = await _exchange(
            decrypt_national_id(row.refresh_token_encrypted)
        )
        row.access_token_encrypted = encrypt_national_id(access)
        row.refresh_token_encrypted = encrypt_national_id(refresh)
        row.expires_at = expires_at
        await db.commit()
        return True


async def access_token(*, margin: timedelta = REFRESH_BEFORE, rejected: str | None = None) -> str:
    global _failed_at
    forced = margin > REFRESH_BEFORE
    for _ in range(WAIT_TURNS):
        token, left = await _load()
        alive = left > timedelta(0) and token != rejected
        if alive and left > margin:
            return token
        cooling = time.monotonic() - _failed_at < RETRY_AFTER_SECONDS
        if cooling and not forced:
            if alive:
                return token
            raise ZaloError("vừa gia hạn lỗi")
        try:
            done = await _refresh(margin, rejected)
        except ZaloError as exc:
            _failed_at = time.monotonic()
            logger.error("zalo_refresh_failed reason=%s", exc)
            if alive and not forced:
                return token
            raise
        if not done:
            if alive:
                return token
            await asyncio.sleep(0.5)
    raise ZaloError("đang chờ gia hạn")


async def _post(token: str, phone: str, code: str) -> int:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                SEND_URL,
                headers={"access_token": token},
                json={
                    "phone": "84" + phone.removeprefix("0"),
                    "template_id": settings.ZALO_OTP_TEMPLATE_ID,
                    "template_data": {settings.ZALO_OTP_PARAM: code},
                    "tracking_id": uuid.uuid4().hex,
                },
            )
        return int(resp.json()["error"])
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        logger.error("zalo_unreachable kind=%s", type(exc).__name__)
        raise ZaloError("Zalo không trả lời") from exc


async def send_otp(phone: str, code: str) -> None:
    token = await access_token()
    result = await _post(token, phone, code)
    if result == TOKEN_INVALID:
        result = await _post(await access_token(rejected=token), phone, code)
    if result != 0:
        logger.error("zalo_failed code=%s", result)
        raise ZaloError(f"code={result}", unreachable=result in NO_ZALO)


async def keep_warm() -> bool:
    if settings.SMS_PROVIDER.lower() != "zalo":
        return False
    await access_token(margin=KEEP_WARM)
    return True
