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
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import WalletTransactionType
from app.core.exceptions import NotFoundError
from app.core.logging import log_event
from app.core.money import vnd
from app.core.pii import mask_phone
from app.database import get_db
from app.deps import require_permission
from app.domains.iam.models import StaffUser
from app.domains.payments import service as payments_service
from app.domains.payments.models import DriverWallet, WalletTransaction
from app.domains.users.models import User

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
