"""Liên kết ví ZaloPay (Agreement / Auto Debit).

Theo https://docs.zalopay.vn/docs/specs/agreement-bind (và agreement-query, agreement-unbind). Chữ ký là
HMAC-SHA256 của các trường nối bằng `|`: lời gọi đi ký bằng key1, callback ZaloPay gửi về ký bằng key2.
"""

import hashlib
import hmac
import logging
import time
from dataclasses import dataclass

import httpx

from app.config import settings
from app.core.exceptions import AppError

logger = logging.getLogger("goan.zalopay")

CONFIRMED = 1
CANCELLED = (3, 4)  # 3: khách huỷ liên kết, 4: bị vô hiệu


def configured() -> bool:
    return bool(settings.ZALOPAY_APP_ID and settings.ZALOPAY_KEY1 and settings.ZALOPAY_KEY2)


def sign(key: str, *parts: object) -> str:
    return hmac.new(key.encode(), "|".join(map(str, parts)).encode(), hashlib.sha256).hexdigest()


def callback_is_genuine(data: str, mac: str) -> bool:
    return configured() and hmac.compare_digest(sign(settings.ZALOPAY_KEY2, data), mac)


@dataclass
class Agreement:
    status: int
    binding_id: str
    pay_token: str
    masked_phone: str | None


async def _post(path: str, form: dict) -> dict:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.post(f"{settings.ZALOPAY_BASE_URL}/v2/agreement/{path}", data=form)
            res.raise_for_status()
            return res.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("ZaloPay không trả lời: %s", type(exc).__name__)
        raise AppError("ZaloPay đang bận. Thử lại sau ít phút") from exc


async def bind(app_trans_id: str, identifier: str) -> str:
    """Mở yêu cầu liên kết, trả về đường dẫn mở app ZaloPay để khách xác nhận."""
    now = int(time.time() * 1000)
    app_id = settings.ZALOPAY_APP_ID
    data, kind, limit = "{}", "WALLET", 0
    body = await _post(
        "bind",
        {
            "app_id": app_id,
            "app_trans_id": app_trans_id,
            "req_date": now,
            "identifier": identifier,
            "max_amount": limit,
            "binding_type": kind,
            "binding_data": data,
            "redirect_deep_link": settings.ZALOPAY_RETURN_LINK,
            "callback_url": f"{settings.PUBLIC_BASE_URL}{settings.API_V1_PREFIX}/public/zalopay/callback",
            "mac": sign(
                settings.ZALOPAY_KEY1, app_id, app_trans_id, data, kind, identifier, limit, now
            ),
        },
    )
    link = body.get("deep_link")
    if body.get("return_code") != 1 or not link:
        logger.warning("ZaloPay từ chối liên kết: %s", body.get("sub_return_code"))
        raise AppError("ZaloPay chưa nhận yêu cầu liên kết. Thử lại sau ít phút")
    return str(link)


async def query(app_trans_id: str) -> Agreement | None:
    """Trạng thái thật của một yêu cầu liên kết. None = khách chưa xác nhận."""
    now = int(time.time() * 1000)
    app_id = settings.ZALOPAY_APP_ID
    body = await _post(
        "query",
        {
            "app_id": app_id,
            "app_trans_id": app_trans_id,
            "req_date": now,
            "mac": sign(settings.ZALOPAY_KEY1, app_id, app_trans_id, now),
        },
    )
    d = body.get("data") or {}
    if body.get("return_code") != 1 or not d.get("binding_id"):
        return None
    return Agreement(
        status=int(d.get("status") or 0),
        binding_id=str(d["binding_id"]),
        pay_token=str(d.get("pay_token") or ""),
        masked_phone=d.get("masked_user_phone"),
    )


async def unbind(identifier: str, binding_id: str) -> None:
    now = int(time.time() * 1000)
    app_id = settings.ZALOPAY_APP_ID
    body = await _post(
        "unbind",
        {
            "app_id": app_id,
            "identifier": identifier,
            "binding_id": binding_id,
            "req_date": now,
            "mac": sign(settings.ZALOPAY_KEY1, app_id, identifier, binding_id, now),
        },
    )
    if body.get("return_code") != 1:
        logger.warning("ZaloPay từ chối huỷ liên kết: %s", body.get("sub_return_code"))
        raise AppError("ZaloPay chưa huỷ được liên kết. Thử lại sau ít phút")
