from __future__ import annotations

import asyncio
import logging
import sys

from app.config import settings
from app.core.phone import normalize_phone
from app.core.security import generate_otp
from app.integrations import sms


async def main() -> int:
    logging.basicConfig(level=logging.ERROR, format="%(message)s")
    phone = normalize_phone(sys.argv[1])
    real = "--that" in sys.argv[2:]
    if settings.SMS_PROVIDER.lower() != "esms":
        print("SMS_PROVIDER chưa phải esms")
        return 1
    text = sms.otp_text(generate_otp())
    try:
        await sms._send(phone, text, sandbox=not real)
    except sms.SmsError:
        print("eSMS từ chối, lý do ở dòng trên")
        return 1
    print("eSMS đã nhận tin gửi thật" if real else "eSMS nhận khoá, Brandname và mẫu tin")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
