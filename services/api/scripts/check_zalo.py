from __future__ import annotations

import asyncio
import logging
import sys

from app.config import settings
from app.core.phone import normalize_phone
from app.core.security import generate_otp
from app.database import engine
from app.integrations import zalo


async def main() -> int:
    logging.basicConfig(level=logging.ERROR, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if not (settings.ZALO_APP_ID and settings.ZALO_APP_SECRET and settings.ZALO_OTP_TEMPLATE_ID):
        print("Thiếu App ID, Secret Key hoặc mã mẫu tin")
        return 1
    try:
        if sys.argv[1] == "save":
            await zalo.store(sys.stdin.readline().strip())
            print("Zalo đã cấp khoá mới cho GoAn")
        else:
            await zalo.send_otp(normalize_phone(sys.argv[2]), generate_otp())
            print("Zalo đã nhận tin gửi thật")
    except zalo.ZaloError as exc:
        print(f"Zalo từ chối: {exc}")
        return 1
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
