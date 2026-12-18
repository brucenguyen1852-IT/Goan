"""Console: tình trạng hệ thống, link tải app, và mã OTP giai đoạn chạy thử.

Mục đích: người vận hành làm được các việc thường ngày ngay trong Console, không phải mở
Terminal trên máy Mac. Mọi request vào đây đều qua audit middleware (ai xem, lúc nào).
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import get_redis, require_permission
from app.domains.auth.service import PILOT_OTP_LIST
from app.domains.iam.models import StaffUser

router = APIRouter(prefix="/ops", tags=["ops-system"])


class Check(BaseModel):
    name: str
    ok: bool
    detail: str


class SystemStatus(BaseModel):
    checked_at: datetime
    env: str
    sms_mode: str
    checks: list[Check]
    rider_android_url: str
    driver_android_url: str


def _ping_workers() -> int:
    from app.workers.celery_app import celery_app

    try:
        return len(celery_app.control.ping(timeout=1.5) or [])
    except Exception:
        return -1


@router.get("/system/status", response_model=SystemStatus)
async def system_status(
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
    _: StaffUser = Depends(require_permission("ops:fleet:read")),
) -> SystemStatus:
    checks: list[Check] = []
    try:
        t0 = time.perf_counter()
        await db.execute(text("select 1"))
        checks.append(
            Check(
                name="Cơ sở dữ liệu",
                ok=True,
                detail=f"phản hồi {int((time.perf_counter() - t0) * 1000)} ms",
            )
        )
    except Exception as exc:  # pragma: no cover - chỉ khi DB chết
        checks.append(Check(name="Cơ sở dữ liệu", ok=False, detail=str(exc)[:120]))
    try:
        await redis.ping()
        checks.append(Check(name="Redis (hàng đợi, phiên)", ok=True, detail="hoạt động"))
    except Exception as exc:  # pragma: no cover
        checks.append(Check(name="Redis (hàng đợi, phiên)", ok=False, detail=str(exc)[:120]))
    workers = await asyncio.get_running_loop().run_in_executor(None, _ping_workers)
    checks.append(
        Check(
            name="Tiến trình chạy nền",
            ok=workers > 0,
            detail=f"{workers} tiến trình đang trả lời"
            if workers > 0
            else "không thấy tiến trình nào (đối soát, nhả tiền ví bị dừng)",
        )
    )
    links = await _app_links(redis)
    return SystemStatus(
        checked_at=datetime.now(timezone.utc),
        env=settings.ENV,
        sms_mode="Chạy thử — chưa gửi SMS, mã xem trong Console"
        if settings.SMS_PROVIDER == "log"
        else f"Gửi SMS qua {settings.SMS_PROVIDER}",
        checks=checks,
        rider_android_url=links["rider"],
        driver_android_url=links["driver"],
    )


APP_LINKS_KEY = "ops:app-links"


async def _app_links(redis: Redis) -> dict[str, str]:
    """Link tải APK mới nhất: sửa được trên Console (lưu Redis), mặc định lấy từ cấu hình."""
    links = {"rider": settings.APP_RIDER_ANDROID_URL, "driver": settings.APP_DRIVER_ANDROID_URL}
    try:
        raw = await redis.get(APP_LINKS_KEY)
        if raw:
            links.update({k: v for k, v in json.loads(raw).items() if k in links and v})
    except Exception:
        pass
    return links


class AppLinksUpdate(BaseModel):
    rider_android_url: str
    driver_android_url: str


@router.put("/system/app-links", response_model=SystemStatus)
async def update_app_links(
    body: AppLinksUpdate,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
    staff: StaffUser = Depends(require_permission("iam:staff:write")),
) -> SystemStatus:
    from app.core.exceptions import AppError

    for url in (body.rider_android_url, body.driver_android_url):
        if not url.startswith("https://"):
            raise AppError("Link tải app phải bắt đầu bằng https://")
    await redis.set(
        APP_LINKS_KEY,
        json.dumps({"rider": body.rider_android_url, "driver": body.driver_android_url}),
    )
    return await system_status(db=db, redis=redis, _=staff)


class PilotOtp(BaseModel):
    phone: str
    code: str
    issued_at: datetime
    seconds_left: int


class PilotOtpList(BaseModel):
    enabled: bool
    items: list[PilotOtp]


@router.get("/pilot/otps", response_model=PilotOtpList)
async def pilot_otps(
    redis: Redis = Depends(get_redis),
    _: StaffUser = Depends(require_permission("pii:full:read")),
) -> PilotOtpList:
    """Mã OTP vừa cấp (chỉ khi chưa có SMS thật). Mã đã dùng hoặc hết hạn không hiện nữa."""
    if settings.SMS_PROVIDER != "log":
        return PilotOtpList(enabled=False, items=[])
    now = int(time.time())
    items: list[PilotOtp] = []
    seen: set[str] = set()
    for raw in await redis.lrange(PILOT_OTP_LIST, 0, 49):  # type: ignore[misc]
        d = json.loads(raw)
        if d["phone"] in seen:
            continue
        seen.add(d["phone"])
        left = settings.OTP_TTL_SECONDS - (now - int(d["at"]))
        current = await redis.get(f"otp:{d['phone']}")
        current = current.decode() if isinstance(current, bytes) else current
        if left <= 0 or current != d["code"]:
            continue  # đã dùng, đã hết hạn, hoặc đã có mã mới hơn
        items.append(
            PilotOtp(
                phone=d["phone"],
                code=d["code"],
                issued_at=datetime.fromtimestamp(int(d["at"]), timezone.utc),
                seconds_left=left,
            )
        )
    return PilotOtpList(enabled=True, items=items)
