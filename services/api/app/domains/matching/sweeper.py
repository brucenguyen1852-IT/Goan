import asyncio
import logging
import time

from app.config import settings
from app.core import alerts
from app.database import SessionFactory
from app.domains.fraud import selfie
from app.domains.matching import service as matching_service
from app.domains.trips import hourly, live_card
from app.domains.users import service as users_service
from app.redis_client import get_redis

logger = logging.getLogger("goan.matching.sweeper")

LOCK_KEY = "matching:sweep"
IDLE_EVERY_SECONDS = 60
HIRE_EVERY_SECONDS = 20
LOCK_SECONDS = 30


async def run_once() -> None:
    redis = get_redis()
    if not await redis.set(LOCK_KEY, "1", nx=True, px=LOCK_SECONDS * 1000):
        return
    started = time.monotonic()
    try:
        async with SessionFactory() as db:
            await matching_service.advance_searches(db, redis)
            await matching_service.sweep_queued(db, redis)
            await live_card.tick()
            if await redis.set("drivers:idle_sweep", "1", nx=True, ex=IDLE_EVERY_SECONDS):
                await users_service.offline_idle_drivers(db, redis)
                await selfie.sweep(db, redis)
            if await redis.set("trips:hire_sweep", "1", nx=True, ex=HIRE_EVERY_SECONDS):
                await hourly.sweep_notices(db)
    finally:
        took = time.monotonic() - started
        if took < LOCK_SECONDS:
            rest = settings.MATCHING_SWEEP_SECONDS * 0.9 - took
            await redis.pexpire(LOCK_KEY, max(int(rest * 1000), 1))


async def run_forever() -> None:
    while True:
        started = time.monotonic()
        try:
            await run_once()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Lỗi ở vòng quét ghép chuyến", exc_info=True)
            alerts.report(exc, "vòng quét ghép chuyến")
        await asyncio.sleep(
            max(settings.MATCHING_SWEEP_SECONDS - (time.monotonic() - started), 0.5)
        )
