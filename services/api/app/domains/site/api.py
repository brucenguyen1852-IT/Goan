import asyncio
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from redis.asyncio import Redis

from app.core import alerts
from app.core.exceptions import AppError, NotFoundError, RateLimitedError
from app.core.phone import InvalidPhoneError, normalize_phone
from app.domains.geo.index import Spot
from app.domains.geo.router import (
    CENTER,
    PLACE_ID,
    SESSION,
    PlaceHint,
    PlaceSpot,
    find_hints,
    find_spot,
)
from app.integrations import google_maps
from app.redis_client import get_redis

router = APIRouter(prefix="/public/site", tags=["public"], include_in_schema=False)

LEADS_PER_HOUR = 5
LEADS_PER_DAY = 100
KINDS = {
    "quan": "Quán nhậu, nhà hàng",
    "tiec": "Tiệc cưới, khách sạn",
    "gara": "Gara, rửa xe, đăng kiểm",
    "khac": "Khác",
}


class PartnerLead(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    venue: str = Field(min_length=2, max_length=120)
    kind: Literal["quan", "tiec", "gara", "khac"]
    address: str = Field(min_length=4, max_length=200)
    contact: str = Field(min_length=2, max_length=80)
    phone: str = Field(max_length=20)
    note: str = Field(default="", max_length=400)

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        try:
            return normalize_phone(value)
        except InvalidPhoneError as exc:
            raise ValueError(str(exc)) from exc


@router.get("/places", response_model=list[PlaceHint])
async def site_places(
    q: str = Query(min_length=1, max_length=160),
    session: str | None = Query(default=None, pattern=r"^[A-Za-z0-9-]{16,64}$"),
) -> list[PlaceHint]:
    """Gợi ý địa chỉ cho ô xem giá trên website, không cần đăng nhập."""
    return (await find_hints(q, Spot(*CENTER), session or uuid.uuid4().hex, web=True))[:6]


@router.get("/places/spot", response_model=PlaceSpot)
async def site_place_spot(
    place_id: str = PLACE_ID,
    session: str = SESSION,
    name: str = Query(min_length=1, max_length=200),
) -> PlaceSpot:
    """Toạ độ của gợi ý vừa chọn trên website."""
    if not google_maps.web_enabled():
        raise NotFoundError("Chưa lấy được vị trí này. Gõ lại địa chỉ")
    return await find_spot(place_id, session, name, web=True)


def _quotas(ip: str) -> tuple[tuple[str, int, int], ...]:
    return (
        (f"site:lead:ip:{ip}", LEADS_PER_HOUR, 3600),
        (f"site:lead:day:{datetime.now(timezone.utc):%Y%m%d}", LEADS_PER_DAY, 86400),
    )


async def _admit(redis: Redis, quotas: tuple[tuple[str, int, int], ...]) -> None:
    for key, limit, ttl in quotas:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, ttl)
        if count > limit:
            raise RateLimitedError("Bạn đã gửi nhiều lần liên tiếp. Thử lại sau một giờ nhé")


@router.post("/partner-lead", status_code=202)
async def site_partner_lead(
    payload: PartnerLead, request: Request, redis: Redis = Depends(get_redis)
) -> dict[str, bool]:
    """Quán, gara để lại thông tin trên website; GoAn nhận qua email."""
    failed = AppError("Chưa gửi được lúc này. Bạn thử lại sau ít phút nhé")
    if not alerts.enabled():
        raise failed
    quotas = _quotas(request.client.host if request.client else "unknown")
    await _admit(redis, quotas)
    sent = await asyncio.to_thread(
        alerts.notice,
        "[GoAn] Quán, gara muốn hợp tác",
        [
            f"Tên: {payload.venue}",
            f"Loại: {KINDS[payload.kind]}",
            f"Địa chỉ: {payload.address}",
            f"Người liên hệ: {payload.contact}",
            f"Điện thoại: {payload.phone}",
            f"Ghi chú: {payload.note or 'không có'}",
            "",
            "Họ tự điền ở trang goan/doi-tac. Gọi lại, rồi tạo mã QR trong Console.",
        ],
    )
    if not sent:
        for key, _, _ in quotas:
            await redis.decr(key)
        raise failed
    return {"ok": True}
