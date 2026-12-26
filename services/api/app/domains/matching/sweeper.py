"""Vòng quét ghép chuyến, chạy trong tiến trình API.

Celery beat quét mỗi phút là quá thưa cho việc này: khách đứng ngoài đường chờ từng giây. Vòng
quét chạy vài giây một nhịp; khoá Redis bảo đảm chỉ một tiến trình API làm mỗi nhịp dù chạy bao
nhiêu bản. API chết thì `expire_stale_matching` của Celery vẫn đóng được chuyến quá hạn.
"""

import asyncio
import logging
import time

from app.config import settings
from app.core import alerts
from app.database import SessionFactory
from app.domains.fraud import selfie
from app.domains.matching import service as matching_service
from app.domains.users import service as users_service
from app.redis_client import get_redis

logger = logging.getLogger("goan.matching.sweeper")

LOCK_KEY = "matching:sweep"
IDLE_EVERY_SECONDS = 60


async def run_once() -> None:
    redis = get_redis()
    if not await redis.set(LOCK_KEY, "1", nx=True, px=int(settings.MATCHING_SWEEP_SECONDS * 900)):
        return
    async with SessionFactory() as db:
        await matching_service.advance_searches(db, redis)
        if await redis.set("drivers:idle_sweep", "1", nx=True, ex=IDLE_EVERY_SECONDS):
            await users_service.offline_idle_drivers(db, redis)
            await selfie.sweep(db, redis)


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
