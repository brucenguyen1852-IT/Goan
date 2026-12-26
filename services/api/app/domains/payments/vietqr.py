"""Ảnh mã VietQR có sẵn số tiền và nội dung chuyển khoản về tài khoản GoAn."""

from decimal import Decimal
from urllib.parse import quote

from app.config import settings


def vietqr_url(amount: Decimal, note: str) -> str:
    return (
        f"https://img.vietqr.io/image/{settings.BANK_BIN}-{settings.BANK_ACCOUNT_NO}-compact2.png"
        f"?amount={int(amount)}&addInfo={quote(note)}&accountName={quote(settings.BANK_ACCOUNT_NAME)}"
    )
