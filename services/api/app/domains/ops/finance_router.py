"""Console: công nợ tài xế khi khách trả tiền mặt/chuyển khoản thẳng cho tài xế.

Tài xế cầm toàn bộ tiền khách trả; phần của GoAn (hoa hồng, bảo hiểm…) thành số âm trên ví tài
xế. Nhân viên tài chính xem danh sách nợ và ghi nhận khi tài xế nộp tiền.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import WalletTransactionType
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import log_event
from app.core.money import vnd
from app.core.pii import mask_phone
from app.database import get_db
from app.deps import require_permission
from app.domains.iam.models import StaffUser
from app.domains.loyalty import service as loyalty
from app.domains.notifications import service as notifications
from app.domains.partners.models import PartnerCommission
from app.domains.payments import service as payments_service
from app.domains.payments.models import BankTransfer, DriverWallet, WalletTransaction
from app.domains.users.models import DriverProfile, User

router = APIRouter(prefix="/ops/finance", tags=["ops-finance"])
logger = logging.getLogger("goan.finance")


class DriverBalanceOut(BaseModel):
    driver_id: uuid.UUID
    full_name: str
    phone: str | None
    available: Decimal
    pending: Decimal
    balance: Decimal
    owes: Decimal
    blocked: bool
    last_settled_at: datetime | None


class SettleRequest(BaseModel):
    amount: Decimal = Field(gt=0)
    note: str = Field(min_length=3, max_length=200)


@router.get("/driver-balances", response_model=list[DriverBalanceOut])
async def driver_balances(
    only_debt: bool = True,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission("finance:wallet:read")),
) -> list[DriverBalanceOut]:
    rows = (
        await db.execute(select(DriverWallet, User).join(User, User.id == DriverWallet.driver_id))
    ).all()
    out = []
    for w, u in rows:
        bal = vnd(w.available_balance + w.pending_balance)
        if only_debt and bal >= 0:
            continue
        last = (
            await db.execute(
                select(WalletTransaction.created_at)
                .where(
                    WalletTransaction.driver_id == u.id,
                    WalletTransaction.type == WalletTransactionType.DEBT_SETTLEMENT,
                )
                .order_by(WalletTransaction.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        out.append(
            DriverBalanceOut(
                driver_id=u.id,
                full_name=u.full_name,
                phone=mask_phone(u.phone),
                available=vnd(w.available_balance),
                pending=vnd(w.pending_balance),
                balance=bal,
                owes=vnd(-bal) if bal < 0 else Decimal("0"),
                blocked=bal < -settings.DRIVER_CASH_DEBT_LIMIT,
                last_settled_at=last,
            )
        )
    out.sort(key=lambda r: r.balance)
    return out


@router.post("/drivers/{driver_id}/settle", response_model=DriverBalanceOut)
async def settle(
    driver_id: uuid.UUID,
    body: SettleRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("finance:payout:create")),
) -> DriverBalanceOut:
    user = await db.get(User, driver_id)
    if user is None:
        raise NotFoundError("Không tìm thấy tài xế")
    await payments_service.settle_driver_debt(db, driver_id, body.amount)
    await db.commit()
    log_event(
        logger,
        "driver_debt_settled",
        driver_id=str(driver_id),
        amount=str(body.amount),
        by=str(staff.id),
        note=body.note,
    )
    w = await db.get(DriverWallet, driver_id)
    if w is None:
        raise NotFoundError("Tài xế chưa có ví")
    bal = vnd(w.available_balance + w.pending_balance)
    return DriverBalanceOut(
        driver_id=user.id,
        full_name=user.full_name,
        phone=mask_phone(user.phone),
        available=vnd(w.available_balance),
        pending=vnd(w.pending_balance),
        balance=bal,
        owes=vnd(-bal) if bal < 0 else Decimal("0"),
        blocked=bal < -settings.DRIVER_CASH_DEBT_LIMIT,
        last_settled_at=datetime.now(timezone.utc),
    )


# --- Tiền về mà không tự khớp --------------------------------------------------------------


class LooseTransferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    amount: Decimal
    content: str
    created_at: datetime


class MatchTransferRequest(BaseModel):
    code: str = Field(min_length=8, max_length=20, description="Mã TX… của tài xế hoặc MH… của đơn")


class CloseTransferRequest(BaseModel):
    note: str = Field(min_length=5, max_length=300)


async def _loose_transfer(db: AsyncSession, transfer_id: uuid.UUID) -> BankTransfer:
    # Khoá dòng: hai người cùng bấm thì người sau phải thấy khoản đã xử lý, không cộng tiền hai lần.
    row = await db.scalar(
        select(BankTransfer).where(BankTransfer.id == transfer_id).with_for_update()
    )
    if row is None:
        raise NotFoundError("Không tìm thấy khoản chuyển này")
    if row.matched or row.handled_at is not None:
        raise ConflictError("Khoản này đã được xử lý rồi")
    return row


@router.get("/loose-transfers", response_model=list[LooseTransferOut])
async def loose_transfers(
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission("finance:wallet:read")),
) -> list[BankTransfer]:
    """Tiền đã vào tài khoản GoAn nhưng chưa biết của ai: gõ sai mã, chuyển thiếu, trả hai lần."""
    rows = await db.scalars(
        select(BankTransfer)
        .where(BankTransfer.matched.is_(False), BankTransfer.handled_at.is_(None))
        .order_by(BankTransfer.created_at)
        .limit(200)
    )
    return list(rows)


@router.post("/loose-transfers/{transfer_id}/match", status_code=204, response_model=None)
async def match_transfer(
    transfer_id: uuid.UUID,
    body: MatchTransferRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("finance:payout:create")),
) -> None:
    """Gắn khoản tiền vào đúng mã. Kết quả giống hệt khi khách gõ đúng ngay từ đầu."""
    row = await _loose_transfer(db, transfer_id)
    code = body.code.upper().replace(" ", "").removeprefix("GOAN")
    if code.startswith("MH"):
        order = await loyalty.pay_order(db, code, row.amount)
        if order is None:
            raise ConflictError("Mã đơn không đúng, đơn đã giao, hoặc tiền chuyển chưa đủ giá đơn")
        row.order_id, owner = order.id, order.user_id
        title, text = "GoAn đã nhận tiền của bạn", "Mở app để xem thẻ quà hoặc gói hội viên."
    else:
        owner_id = await db.scalar(
            select(DriverProfile.user_id).where(DriverProfile.debt_code == code)
        )
        if owner_id is None:
            raise NotFoundError("Không có tài xế nào dùng mã này")
        await payments_service.settle_driver_debt(db, owner_id, row.amount)
        row.driver_id = owner = owner_id
        title, text = "GoAn đã nhận tiền của bạn", "Công nợ trong ví đã được trừ."
    row.matched, row.handled_at, row.handled_by = True, datetime.now(timezone.utc), staff.id
    row.handled_note = f"Khớp tay với {code}"
    await db.commit()
    log_event(logger, "bank_transfer_matched", id=str(row.id), amount=str(row.amount))
    await notifications.send_push(db, owner, title=title, body=text, data={"type": "order_paid"})


@router.post("/loose-transfers/{transfer_id}/close", status_code=204, response_model=None)
async def close_transfer(
    transfer_id: uuid.UUID,
    body: CloseTransferRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("finance:payout:create")),
) -> None:
    """Đã trả lại khách, hoặc tiền không liên quan. Không đụng tới ví hay đơn nào."""
    row = await _loose_transfer(db, transfer_id)
    row.handled_at, row.handled_by = datetime.now(timezone.utc), staff.id
    row.handled_note = body.note.strip()
    await db.commit()


# --- Hoa hồng cho quán ----------------------------------------------------------------------


class CommissionPaidRequest(BaseModel):
    amount: Decimal = Field(gt=0, description="Số vừa chuyển; phải đúng bằng số còn nợ")


@router.post("/partners/{partner_id}/commission-paid", status_code=204, response_model=None)
async def commission_paid(
    partner_id: uuid.UUID,
    body: CommissionPaidRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("finance:payout:create")),
) -> None:
    """Ghi nhận đã chuyển tiền hoa hồng cho quán. GoAn chuyển khoản tay, ở đây chỉ ghi sổ."""
    rows = list(
        await db.scalars(
            select(PartnerCommission)
            .where(PartnerCommission.partner_id == partner_id, PartnerCommission.paid_at.is_(None))
            .with_for_update()
        )
    )
    owed = sum((r.amount for r in rows), Decimal("0"))
    # Có chuyến mới chen vào giữa lúc xem và lúc bấm: không được đánh dấu trả khoản chưa trả.
    if owed != vnd(body.amount):
        raise ConflictError("Số còn nợ vừa thay đổi. Tải lại trang rồi kiểm tra lại")
    now = datetime.now(timezone.utc)
    for r in rows:
        r.paid_at = now
    await db.commit()
    log_event(
        logger,
        "partner_commission_paid",
        partner_id=str(partner_id),
        amount=str(owed),
        by=str(staff.id),
    )
