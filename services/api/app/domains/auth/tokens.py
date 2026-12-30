from __future__ import annotations

import logging
import time

from redis.asyncio import Redis

from app.config import settings
from app.core.logging import log_event

logger = logging.getLogger("goan.auth.tokens")

ACTIVE_KEY = "refresh:active:{jti}"
USED_KEY = "refresh:used:{jti}"
FAMILY_REVOKED_KEY = "refresh:revoked_family:{family}"


def _ttl_seconds() -> int:
    return settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600


class TokenReuseDetected(Exception):
    pass


async def register(redis: Redis, *, jti: str, family: str) -> None:
    ttl = _ttl_seconds()
    try:
        await redis.set(ACTIVE_KEY.format(jti=jti), family, ex=ttl)
    except Exception:
        logger.warning("Redis lỗi khi đăng ký refresh token, bỏ qua", exc_info=True)


async def revoke_family(redis: Redis, family: str) -> None:
    try:
        await redis.set(FAMILY_REVOKED_KEY.format(family=family), "1", ex=_ttl_seconds())
    except Exception:
        logger.warning("Redis lỗi khi thu hồi họ token", exc_info=True)


async def is_family_revoked(redis: Redis, family: str) -> bool:
    try:
        return bool(await redis.exists(FAMILY_REVOKED_KEY.format(family=family)))
    except Exception:
        logger.warning("Redis lỗi khi kiểm tra họ token, cho qua", exc_info=True)
        return False


async def is_used(redis: Redis, jti: str) -> bool:
    return bool(await redis.exists(USED_KEY.format(jti=jti)))


def _cutoff_key(user_id: str) -> str:
    return f"refresh:only:{user_id}"


async def keep_only(redis: Redis, *, user_id: str, family: str) -> None:
    await redis.set(_cutoff_key(user_id), f"{int(time.time())}|{family}", ex=_ttl_seconds())


async def is_cut_off(redis: Redis, *, user_id: str, family: str | None, issued_at: int) -> bool:
    try:
        raw = await redis.get(_cutoff_key(user_id))
    except Exception:
        logger.warning("Redis lỗi khi kiểm tra mốc đăng xuất, cho qua", exc_info=True)
        return False
    if not raw:
        return False
    at, kept = (raw.decode() if isinstance(raw, bytes) else str(raw)).split("|", 1)
    return family != kept and issued_at < int(at)


async def consume(redis: Redis, *, jti: str, family: str, user_id: str) -> None:
    used_key = USED_KEY.format(jti=jti)
    try:
        first_use = await redis.set(used_key, "1", nx=True, ex=_ttl_seconds())
    except Exception:
        logger.warning("Redis lỗi khi kiểm tra token đã tiêu, cho qua", exc_info=True)
        return

    if not first_use:
        await revoke_family(redis, family)
        log_event(
            logger,
            "refresh_token_reuse_detected",
            user_id=user_id,
            family=family,
            action="revoked_whole_family",
        )
        raise TokenReuseDetected(
            "Refresh token đã được sử dụng trước đó — toàn bộ phiên đăng nhập của thiết bị này đã bị thu hồi"
        )

    try:
        await redis.delete(ACTIVE_KEY.format(jti=jti))
    except Exception:
        logger.warning("Redis lỗi khi đánh dấu token đã tiêu", exc_info=True)
