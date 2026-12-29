from __future__ import annotations

import logging

import httpx

from app.config import settings
from app.integrations import zalo

logger = logging.getLogger("goan.sms")

ESMS_URL = "https://rest.esms.vn/MainService.svc/json/SendMultipleMessage_V4_post_json/"
SEND_FAILED = "Không gửi được tin nhắn, vui lòng thử lại sau ít phút"
NO_ZALO = "Số này chưa nhận được tin Zalo của GoAn. Bạn dùng số đang có Zalo, hoặc liên hệ GoAn để được giúp"


class SmsError(Exception):
    pass


def esms_ready() -> bool:
    return bool(settings.SMS_API_KEY and settings.SMS_SECRET_KEY and settings.SMS_BRANDNAME)


def otp_text(code: str) -> str:
    template = (
        settings.SMS_OTP_TEMPLATE
        or "{code} la ma xac thuc GoAn cua ban. Ma co hieu luc 5 phut. Khong chia se ma nay cho bat ky ai."
    )
    return template.replace("{code}", code).replace("{OTP}", code)


async def send_otp(phone: str, code: str) -> str:
    provider = (settings.SMS_PROVIDER or "log").lower()
    if provider == "log":
        logger.warning("OTP_PILOT phone=%s code=%s", phone, code)
        return "console"
    if provider == "zalo":
        try:
            await zalo.send_otp(phone, code)
            return "zalo"
        except Exception as exc:
            if not isinstance(exc, zalo.ZaloError):
                logger.error("zalo_broken kind=%s", type(exc).__name__)
            if not esms_ready():
                no_zalo = isinstance(exc, zalo.ZaloError) and exc.unreachable
                raise SmsError(NO_ZALO if no_zalo else SEND_FAILED) from exc
    await _send(phone, otp_text(code))
    return "sms"


def sends_texts() -> bool:
    provider = (settings.SMS_PROVIDER or "log").lower()
    return provider == "esms" or (provider == "zalo" and esms_ready())


async def send_text(phone: str, text: str) -> bool:
    provider = (settings.SMS_PROVIDER or "log").lower()
    if provider == "log":
        logger.warning("SMS_PILOT phone=%s text=%s", phone, text)
        return False
    if not sends_texts():
        logger.warning("sms_text_skipped reason=no_sms_provider")
        return False
    await _send(phone, text)
    return True


async def _send(phone: str, content: str, *, sandbox: bool = False) -> None:
    provider = (settings.SMS_PROVIDER or "log").lower()
    if sends_texts():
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
