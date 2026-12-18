"""Tài xế nộp công nợ bằng chuyển khoản VietQR, tiền về tự khớp qua webhook ngân hàng.

Nội dung chuyển khoản mang mã riêng của tài xế ("GOAN TX1A2B3C"). Dịch vụ báo biến động số dư
(định dạng SePay) gọi webhook; máy chủ đọc mã, ghi nhận nộp nợ cho đúng tài xế. Mỗi giao dịch
ngân hàng chỉ ghi một lần.
"""

from __future__ import annotations

import hmac
import logging
import re
import secrets
from decimal import Decimal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import PermissionDeniedError
from app.core.logging import log_event
from app.core.money import vnd
from app.database import get_db
from app.deps import get_driver_profile
from app.domains.notifications import service as notifications
from app.domains.payments import service as payments_service
from app.domains.payments.models import BankTransfer
from app.domains.users.models import DriverProfile

logger = logging.getLogger("goan.bank")

router = APIRouter(prefix="/drivers/me", tags=["payments"])
public_router = APIRouter(prefix="/public", tags=["public"])

CODE_RE = re.compile(r"GOAN\s*(TX[0-9A-Z]{6})", re.IGNORECASE)


class DebtPaymentOut(BaseModel):
    configured: bool
    debt: Decimal
    amount: Decimal
    transfer_note: str
    bank_bin: str | None
    account_no: str | None
    account_name: str | None
    qr_image_url: str | None


async def ensure_debt_code(db: AsyncSession, profile: DriverProfile) -> str:
    if not profile.debt_code:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        profile.debt_code = "TX" + "".join(secrets.choice(alphabet) for _ in range(6))
        await db.commit()
    return profile.debt_code


@router.get("/debt-payment", response_model=DebtPaymentOut)
async def debt_payment(
    amount: Decimal | None = None,
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
) -> DebtPaymentOut:
    """Thông tin chuyển khoản nộp công nợ, kèm ảnh mã VietQR có sẵn số tiền và nội dung."""
    balance = await payments_service.driver_balance(db, profile.user_id)
    debt = vnd(-balance) if balance < 0 else Decimal("0")
    pay = vnd(amount) if amount and amount > 0 else debt
    note = f"GOAN {await ensure_debt_code(db, profile)}"
    configured = bool(settings.BANK_BIN and settings.BANK_ACCOUNT_NO)
    qr = None
    if configured and pay > 0:
        qr = (
            f"https://img.vietqr.io/image/{settings.BANK_BIN}-{settings.BANK_ACCOUNT_NO}-compact2.png"
            f"?amount={int(pay)}&addInfo={quote(note)}&accountName={quote(settings.BANK_ACCOUNT_NAME)}"
        )
    return DebtPaymentOut(
        configured=configured,
        debt=debt,
        amount=pay,
        transfer_note=note,
        bank_bin=settings.BANK_BIN or None,
        account_no=settings.BANK_ACCOUNT_NO or None,
        account_name=settings.BANK_ACCOUNT_NAME or None,
        qr_image_url=qr,
    )


@public_router.post("/bank-webhook")
async def bank_webhook(
    request: Request,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Webhook báo tiền về (định dạng SePay). Trả 200 cả khi không khớp để dịch vụ không gửi lại mãi."""
    key = settings.BANK_WEBHOOK_KEY
    given = (authorization or "").removeprefix("Apikey ").strip()
    if not key or not hmac.compare_digest(given, key):
        raise PermissionDeniedError("Sai khoá webhook")
    body = await request.json()
    if str(body.get("transferType", "in")).lower() != "in":
        return {"success": True, "matched": False}
    ref = str(body.get("id") or body.get("referenceCode") or "")[:80]
    content = str(body.get("content") or body.get("description") or "")[:500]
    try:
        amount = vnd(Decimal(str(body.get("transferAmount") or 0)))
    except Exception:
        amount = Decimal("0")
    if not ref or amount <= 0:
        return {"success": True, "matched": False}
    if await db.scalar(select(BankTransfer).where(BankTransfer.provider_ref == ref)) is not None:
        return {"success": True, "matched": False, "duplicate": True}

    m = CODE_RE.search(content.replace(" ", "").upper().replace("GOAN", "GOAN "))
    profile = None
    if m:
        profile = await db.scalar(
            select(DriverProfile).where(DriverProfile.debt_code == m.group(1).upper())
        )
    row = BankTransfer(
        provider_ref=ref,
        amount=amount,
        content=content,
        driver_id=profile.user_id if profile else None,
        matched=profile is not None,
    )
    db.add(row)
    try:
        if profile is not None:
            await payments_service.settle_driver_debt(db, profile.user_id, amount)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return {"success": True, "matched": False, "duplicate": True}
    log_event(logger, "bank_transfer", ref=ref, amount=str(amount), matched=profile is not None)
    if profile is not None:
        fmt = f"{int(amount):,}".replace(",", ".")
        await notifications.send_push(
            db,
            profile.user_id,
            title="GoAn đã nhận tiền nộp",
            body=f"Đã ghi nhận {fmt}đ vào công nợ của bạn.",
            data={"type": "debt_settled"},
        )
    return {"success": True, "matched": profile is not None}
