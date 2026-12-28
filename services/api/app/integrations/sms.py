from __future__ import annotations

import logging

import httpx

from app.config import settings

logger = logging.getLogger("goan.sms")

ESMS_URL = "https://rest.esms.vn/MainService.svc/json/SendMultipleMessage_V4_post_json/"
SEND_FAILED = "Không gửi được tin nhắn, vui lòng thử lại sau ít phút"


class SmsError(Exception):
    pass


def otp_text(code: str) -> str:
    template = (
        settings.SMS_OTP_TEMPLATE
        or "{code} la ma xac thuc GoAn cua ban. Ma co hieu luc 5 phut. Khong chia se ma nay cho bat ky ai."
    )
    return template.replace("{code}", code).replace("{OTP}", code)


async def send_otp(phone: str, code: str) -> None:
    provider = (settings.SMS_PROVIDER or "log").lower()
    if provider == "log":
        logger.warning("OTP_PILOT phone=%s code=%s", phone, code)
        return
    await _send(phone, otp_text(code))


async def send_text(phone: str, text: str) -> None:
    provider = (settings.SMS_PROVIDER or "log").lower()
    if provider == "log":
        logger.warning("SMS_PILOT phone=%s text=%s", phone, text)
        return
    await _send(phone, text)


async def _send(phone: str, content: str, *, sandbox: bool = False) -> None:
    provider = (settings.SMS_PROVIDER or "log").lower()
    if provider == "esms":
        payload = {
            "ApiKey": settings.SMS_API_KEY,
            "SecretKey": settings.SMS_SECRET_KEY,
            "Phone": phone,
            "Content": content,
            "Brandname": settings.SMS_BRANDNAME,
            "SmsType": "2",
            "IsUnicode": "0",
        }
        if sandbox:
            payload["Sandbox"] = "1"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(ESMS_URL, json=payload)
            data = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.error("esms_unreachable kind=%s", type(exc).__name__)
            raise SmsError(SEND_FAILED) from exc
        result = str(data.get("CodeResult")) if isinstance(data, dict) else ""
        if resp.status_code != 200 or result != "100":
            reason = str(data.get("ErrorMessage") or "")[:200] if isinstance(data, dict) else ""
            logger.error(
                "esms_failed status=%s code=%s reason=%s", resp.status_code, result, reason
            )
            raise SmsError(SEND_FAILED)
        return
    raise SmsError(f"SMS_PROVIDER không hỗ trợ: {provider}")
