import json
import logging
import uuid
from datetime import datetime, timezone

from redis.asyncio import Redis

from app.config import settings
from app.redis_client import DRIVER_FIX_KEY, DRIVER_GEO_KEY, DRIVER_TRAIL_KEY, FLEET_CHANNEL

logger = logging.getLogger("goan.fleet")

_PUSH = """
local old = redis.call('HGET', KEYS[1], ARGV[1])
if old and cjson.decode(old)['at'] > ARGV[2] then return 0 end
redis.call('HSET', KEYS[1], ARGV[1], ARGV[3])
redis.call('RPUSH', KEYS[2], ARGV[3])
redis.call('LTRIM', KEYS[2], -tonumber(ARGV[4]), -1)
redis.call('EXPIRE', KEYS[2], ARGV[5])
redis.call('PUBLISH', ARGV[6], ARGV[3])
return 1
"""


async def push_fix(
    redis: Redis, driver_id: uuid.UUID, lat: float, lng: float, at: datetime
) -> None:
    stamp = min(at, datetime.now(timezone.utc)).astimezone(timezone.utc)
    moment = stamp.isoformat(timespec="microseconds")
    fix = json.dumps({"driver_id": str(driver_id), "lat": lat, "lng": lng, "at": moment})
    try:
        await redis.eval(  # type: ignore[misc]
            _PUSH,
            2,
            DRIVER_FIX_KEY,
            DRIVER_TRAIL_KEY.format(driver_id=driver_id),
            str(driver_id),
            moment,
            fix,
            str(settings.OPS_FLEET_TRAIL_POINTS),
            str(settings.OPS_FLEET_TRAIL_SECONDS),
            FLEET_CHANNEL,
        )
    except Exception as exc:
        logger.warning("fleet_push_failed kind=%s", type(exc).__name__)


async def forget(redis: Redis, driver_id: uuid.UUID) -> None:
    try:
        await redis.zrem(DRIVER_GEO_KEY, str(driver_id))
        await redis.hdel(DRIVER_FIX_KEY, str(driver_id))  # type: ignore[misc]
        await redis.delete(DRIVER_TRAIL_KEY.format(driver_id=driver_id))
    except Exception as exc:
        logger.warning("fleet_forget_failed kind=%s", type(exc).__name__)


async def last_fixes(redis: Redis, driver_ids: list[str]) -> dict[str, dict]:
    if not driver_ids:
        return {}
    try:
        rows = await redis.hmget(DRIVER_FIX_KEY, driver_ids)  # type: ignore[misc]
    except Exception as exc:
        logger.warning("fleet_read_failed kind=%s", type(exc).__name__)
        return {}
    return {d: json.loads(raw) for d, raw in zip(driver_ids, rows, strict=True) if raw}


async def trail(redis: Redis, driver_id: uuid.UUID) -> list[dict]:
    try:
        rows = await redis.lrange(DRIVER_TRAIL_KEY.format(driver_id=driver_id), 0, -1)  # type: ignore[misc]
    except Exception as exc:
        logger.warning("fleet_read_failed kind=%s", type(exc).__name__)
        return []
    return [json.loads(raw) for raw in rows]
