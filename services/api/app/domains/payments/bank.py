from __future__ import annotations

import hmac
import logging
import re
import secrets
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import PermissionDeniedError
from app.core.logging import log_event
from app.core.money import MAX_VND, vnd
from app.database import get_db
from app.deps import get_driver_profile
from app.domains.notifications import service as notifications
from app.domains.payments import service as payments_service
from app.domains.payments.models import BankTransfer
from app.domains.payments.vietqr import vietqr_url
from app.domains.users.models import DriverProfile

logger = logging.getLogger("goan.bank")

router = APIRouter(prefix="/drivers/me", tags=["payments"])
public_router = APIRouter(prefix="/public", tags=["public"])

CODE_RE = re.compile(r"GOAN\s*(TX[0-9A-Z]{6})", re.IGNORECASE)
ORDER_RE = re.compile(r"GOAN\s*(MH[0-9A-Z]{6})", re.IGNORECASE)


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
        qr = vietqr_url(pay, note)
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


async def _seen(db: AsyncSession, ref: str) -> bool:
    return (
        await db.scalar(select(BankTransfer.id).where(BankTransfer.provider_ref == ref)) is not None
    )


def split_surplus(db: AsyncSession, row: BankTransfer, price: Decimal) -> None:
    if row.amount <= price:
        return
    parts = row.provider_ref.split("-")
    row.id = row.id or uuid.uuid4()
    root = parts[1] if parts[0] == "du" and len(parts) == 3 else row.id.hex
    db.add(
        BankTransfer(
            provider_ref=f"du-{root}-{uuid.uuid4().hex}",
            amount=row.amount - price,
            content=f"Phần chuyển thừa, cần trả lại khách. Nội dung gốc: {row.content}"[:500],
            **({"created_at": row.created_at} if row.created_at else {}),
        )
    )
    row.amount = price


async def _pay_rider_order(
    db: AsyncSession, code: str, ref: str, amount: Decimal, content: str
) -> dict:
    from app.domains.loyalty import service as loyalty

    order = await loyalty.pay_order(db, code, amount)
    row = BankTransfer(
        provider_ref=ref,
        amount=amount,
        content=content,
        order_id=order.id if order else None,
        matched=order is not None,
    )
    db.add(row)
    if order is not None:
        split_surplus(db, row, order.amount)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if not await _seen(db, ref):
            raise
        return {"success": True, "matched": False, "duplicate": True}
    log_event(logger, "bank_transfer", ref=ref, amount=str(amount), matched=order is not None)
    if order is not None:
        gift = order.kind == loyalty.GIFT
        await notifications.send_push(
            db,
            order.user_id,
            title="Thẻ quà tặng đã sẵn sàng" if gift else "Bạn đã là hội viên GoAn",
            body="Mở app để dùng hoặc gửi tặng." if gift else "Ưu đãi áp dụng từ chuyến tới.",
            data={"type": "order_paid"},
        )
    return {"success": True, "matched": order is not None}


@public_router.post("/bank-webhook")
async def bank_webhook(
    request: Request,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Webhook báo tiền về (định dạng SePay). Trả 200 cả khi không khớp để dịch vụ không gửi lại mãi."""
    key = settings.BANK_WEBHOOK_KEY
    given = (authorization or "").removeprefix("Apikey ").strip()
    if not key or not hmac.compare_digest(given.encode(), key.encode()):
        raise PermissionDeniedError("Sai khoá webhook")
    body = await request.json()
    if str(body.get("transferType", "in")).lower() != "in":
        return {"success": True, "matched": False}
    ref = str(body.get("id") or body.get("referenceCode") or "")[:80]
    content = str(body.get("content") or body.get("description") or "")[:500]
    try:
        amount = vnd(Decimal(str(body.get("transferAmount") or 0)))
        if amount > MAX_VND:
            raise ArithmeticError
    except ArithmeticError:
        logger.error("bank_webhook_bad_amount ref=%s", ref)
        amount = Decimal("0")
    if not ref or amount <= 0:
        return {"success": True, "matched": False}
    if await _seen(db, ref):
        return {"success": True, "matched": False, "duplicate": True}

    text = content.replace(" ", "").upper().replace("GOAN", "GOAN ")
    if (bought := ORDER_RE.search(text)) is not None:
        return await _pay_rider_order(db, bought.group(1), ref, amount, content)
    m = CODE_RE.search(text)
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
        if not await _seen(db, ref):
            raise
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
