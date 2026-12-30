from __future__ import annotations

import asyncio
import logging
import os
import sys

from app import models_registry  # noqa: F401
from app.database import SessionFactory, engine
from app.domains.company.marketing import channels
from app.integrations import facebook


async def main() -> int:
    logging.basicConfig(level=logging.ERROR, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    app_id = os.environ.get("FACEBOOK_APP_ID", "")
    secret, token = (sys.stdin.readline().strip() for _ in range(2))
    if not (app_id and secret and token):
        print("Thiếu App ID, App Secret hoặc mã truy cập")
        return 1
    try:
        found = await facebook.pages(app_id, secret, token)
        wanted = sys.argv[1] if len(sys.argv) > 1 else ""
        page = next((p for p in found if p.id == wanted or (not wanted and len(found) == 1)), None)
        if page is None:
            print("Mã này quản lý các trang sau:" if found else "Mã này chưa có quyền ở trang nào")
            for p in found:
                print(f"  {p.id}  {p.name}")
            return 2 if found else 1
        async with SessionFactory() as db:
            await channels.connect_facebook(db, page_id=page.id, name=page.name, token=page.token)
        print(f"Đã nối trang {page.name}")
    except facebook.FacebookError as exc:
        print(f"Facebook từ chối: {exc}")
        return 1
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
