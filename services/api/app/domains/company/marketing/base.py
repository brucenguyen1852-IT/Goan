import re
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError
from app.domains.company.schemas import Channel
from app.domains.promotions import service as promotions

router = APIRouter(prefix="/ops/company/marketing", tags=["ops-company"])
public_router = APIRouter(prefix="/public/site", tags=["public"], include_in_schema=False)
page_router = APIRouter(tags=["public"], include_in_schema=False)
rider_router = APIRouter(prefix="/offers", tags=["offers"])

WRITE = "company:marketing:write"
SEND = "company:marketing:send"
VIETNAM = timedelta(hours=7)
HeardFrom = Literal[Channel, "friend"]
Page = Literal[
    "/gioi-thieu",
    "/bang-gia",
    "/dich-vu/lai-ho",
    "/dich-vu/hen-gio",
    "/dich-vu/dat-ho",
    "/dich-vu/dua-xe-di-viec",
    "/an-toan",
    "/tai-xe",
    "/doi-tac",
]
ROBOTS = re.compile(
    r"(?<!cu)bot|crawl|spider|preview|facebookexternalhit|whatsapp|curl|wget|python", re.I
)


def now() -> datetime:
    return datetime.now(timezone.utc)


def link_url(code: str) -> str:
    return f"{settings.PUBLIC_BASE_URL.rstrip('/')}/t/l/{code}"


async def public_voucher(db: AsyncSession, code: str | None, *, live: bool = False) -> str | None:
    if not code:
        return None
    promo = await promotions.find(db, code)
    if promo is None or promo.kind != "public":
        raise AppError("Không có voucher công khai nào mang mã này. Tạo ở mục Voucher trước")
    if live and promotions.status_of(promo, now()) != "active":
        raise AppError("Voucher này chưa chạy, đã hết hạn hoặc đã tắt")
    if (
        live
        and promo.total_limit is not None
        and await promotions.used_count(db, promo.id) >= promo.total_limit
    ):
        raise AppError("Voucher này đã hết lượt dùng")
    return promo.code
