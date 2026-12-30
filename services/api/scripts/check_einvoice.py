from __future__ import annotations

import asyncio
import logging

from app.config import settings
from app.integrations import einvoice


async def main() -> int:
    logging.basicConfig(level=logging.ERROR, format="%(message)s")
    if settings.EINVOICE_PROVIDER != "sinvoice":
        print("EINVOICE_PROVIDER chưa phải sinvoice")
        return 1
    try:
        found = await einvoice.templates()
    except einvoice.EinvoiceError as exc:
        print(exc)
        return 1
    print("Đăng nhập được. Mẫu và ký hiệu đang có trên S-Invoice:")
    for template, series in sorted(found):
        print(f"  {template}  {series}")
    if (settings.EINVOICE_TEMPLATE, settings.EINVOICE_SERIES) not in found:
        print(f"Không có mẫu {settings.EINVOICE_TEMPLATE} ký hiệu {settings.EINVOICE_SERIES}")
        return 1
    print(f"Có mẫu {settings.EINVOICE_TEMPLATE} ký hiệu {settings.EINVOICE_SERIES}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
