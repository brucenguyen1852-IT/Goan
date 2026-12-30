import asyncio
import io
import logging
import secrets
import sys
from urllib.parse import urlsplit

import segno

from app.config import settings
from app.database import SessionFactory
from app.domains.iam import service
from app.domains.iam.constants import ACCOUNTANT, CALL_CENTER, HR, MARKETING, ROLES, SALES

ROOMS = {
    "tongdai": CALL_CENTER,
    "ketoan": ACCOUNTANT,
    "nhansu": HR,
    "kinhdoanh": SALES,
    "marketing": MARKETING,
}
WHITE_ON_BLACK, RESET = "\033[38;5;231;48;5;16m", "\033[0m"


def show_qr(uri: str) -> None:
    drawn = io.StringIO()
    segno.make(uri, error="l", micro=False).terminal(drawn, compact=True)
    for row in drawn.getvalue().splitlines():
        print(f"{WHITE_ON_BLACK}{row}{RESET}")


async def main() -> None:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("Mật khẩu chỉ hiện một lần nên phải chạy trong cửa sổ lệnh, có người xem.")
    logging.getLogger("passlib").setLevel(logging.ERROR)
    domain = urlsplit(settings.PUBLIC_BASE_URL).hostname
    async with SessionFactory() as db:
        await service.sync_catalog(db)
    for i, (room, role) in enumerate(ROOMS.items(), 1):
        email, name = f"{room}@{domain}", ROLES[role][0]
        password = "-".join(secrets.token_hex(3) for _ in range(3))
        async with SessionFactory() as db:
            if await service.get_by_email(db, email) is not None:
                print(f"{i}/{len(ROOMS)} {name}: {email} đã có, bỏ qua.")
                continue
            _, uri = await service.create_staff(
                db, email=email, full_name=name, password=password, role_codes=[role]
            )
        print(f"\n{i}/{len(ROOMS)} {name}\n  Trang     : https://{room}.{domain}")
        print(f"  Email     : {email}\n  Mật khẩu  : {password}")
        print("  Quét mã này bằng Google Authenticator:\n")
        show_qr(uri)
        await asyncio.to_thread(input, "Đã lưu mật khẩu và quét mã thì bấm Enter… ")
    print("\nXong. Lỡ mất mật khẩu hay mã: Console, Nhân viên và quyền, Cấp lại đăng nhập.")


if __name__ == "__main__":
    asyncio.run(main())
