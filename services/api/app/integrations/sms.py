"""Gửi tin nhắn OTP.

- `log` (mặc định): không gửi SMS, ghi mã vào log máy chủ ở mức WARNING kèm nhãn OTP_PILOT.
  Chỉ dùng giai đoạn chạy thử nội bộ: người vận hành đọc mã trên máy chủ rồi báo cho người
  dùng. KHÔNG dùng khi mở cho khách thật.
- `esms`: eSMS.vn (tin Brandname chăm sóc khách hàng). Cần đăng ký Brandname và mẫu tin OTP
  với eSMS trước — nhà mạng chặn tin OTP không đúng mẫu đã duyệt.
"""

from __future__ import annotations

import logging

import httpx

from app.config import settings

logger = logging.getLogger("goan.sms")

ESMS_URL = "https://rest.esms.vn/MainService.svc/json/SendMultipleMessage_V4_post_json/"


class SmsError(Exception):
    pass


def otp_text(code: str) -> str:
    template = (
        settings.SMS_OTP_TEMPLATE
        or "{code} la ma xac thuc GoAn cua ban. Ma co hieu luc 5 phut. Khong chia se ma nay cho bat ky ai."
    )
    return template.replace("{code}", code)


async def send_otp(phone: str, code: str) -> None:
    provider = (settings.SMS_PROVIDER or "log").lower()
    if provider == "log":
        logger.warning("OTP_PILOT phone=%s code=%s", phone, code)
        return
    await _send(phone, otp_text(code))


async def send_text(phone: str, text: str) -> None:
    """Tin thông báo (đặt hộ, SOS). Chế độ `log` chỉ ghi log để người vận hành đọc."""
    provider = (settings.SMS_PROVIDER or "log").lower()
    if provider == "log":
        logger.warning("SMS_PILOT phone=%s text=%s", phone, text)
        return
    await _send(phone, text)


async def _send(phone: str, content: str) -> None:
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
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(ESMS_URL, json=payload)
        data = (
            resp.json()
            if resp.headers.get("content-type", "").startswith("application/json")
            else {}
        )
        if resp.status_code != 200 or str(data.get("CodeResult")) != "100":
            logger.error("esms_failed status=%s body=%s", resp.status_code, str(data)[:300])
            raise SmsError("Không gửi được tin nhắn, vui lòng thử lại sau ít phút")
        return
    raise SmsError(f"SMS_PROVIDER không hỗ trợ: {provider}")
