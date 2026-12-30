import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import EscrowStatus, EscrowTransactionType, UserStatus
from app.core.exceptions import ConflictError
from app.core.logging import log_event
from app.core.money import vnd
from app.domains.escrow.models import EscrowTransaction
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User

logger = logging.getLogger("goan.escrow")


async def _lock(db: AsyncSession, profile: DriverProfile) -> None:
    await users_repo.lock_driver_profile(db, profile.user_id)


async def accrue(
    db: AsyncSession,
    profile: DriverProfile,
    driver_payout: Decimal,
    *,
    trip_id: uuid.UUID | None = None,
) -> Decimal:
    driver_payout = vnd(driver_payout)
    await _lock(db, profile)
    if profile.escrow_status is not EscrowStatus.ACCUMULATING:
        return driver_payout

    deduction = vnd(driver_payout * settings.ESCROW_ACCRUAL_RATE)
    remaining_to_target = vnd(max(Decimal("0"), profile.escrow_target - profile.escrow_balance))
    deduction = min(deduction, remaining_to_target)
    if deduction <= 0:
        profile.escrow_status = EscrowStatus.FULFILLED
        return driver_payout

    profile.escrow_balance = vnd(profile.escrow_balance + deduction)
    if profile.escrow_balance >= profile.escrow_target:
        profile.escrow_status = EscrowStatus.FULFILLED

    db.add(
        EscrowTransaction(
            driver_id=profile.user_id,
            trip_id=trip_id,
            type=EscrowTransactionType.ACCRUAL,
            amount=deduction,
            balance_after=profile.escrow_balance,
            note="Trích 15% payout vào ký quỹ",
        )
    )
    await db.flush()
    log_event(
        logger,
        "escrow_accrued",
        driver_id=str(profile.user_id),
        amount=str(deduction),
        balance=str(profile.escrow_balance),
    )
    return vnd(driver_payout - deduction)


async def penalize(
    db: AsyncSession,
    profile: DriverProfile,
    amount: Decimal,
    *,
    note: str,
    trip_id: uuid.UUID | None = None,
) -> Decimal:
    amount = vnd(amount)
    if amount <= 0:
        return profile.escrow_balance

    await _lock(db, profile)
    profile.escrow_balance = vnd(profile.escrow_balance - amount)
    if profile.escrow_balance < profile.escrow_target:
        profile.escrow_status = EscrowStatus.ACCUMULATING

    db.add(
        EscrowTransaction(
            driver_id=profile.user_id,
            trip_id=trip_id,
            type=EscrowTransactionType.PENALTY_DEDUCTION,
            amount=amount,
            balance_after=profile.escrow_balance,
            note=note,
        )
    )
    await db.flush()
    log_event(
        logger,
        "escrow_penalized",
        driver_id=str(profile.user_id),
        amount=str(amount),
        balance=str(profile.escrow_balance),
    )
    return profile.escrow_balance


async def request_refund(db: AsyncSession, profile: DriverProfile) -> EscrowTransaction:
    from app.domains.fraud import guards as fraud_guards

    await _lock(db, profile)
    if profile.user.status is UserStatus.ACTIVE:
        raise ConflictError("Chỉ hoàn ký quỹ khi tài xế ngưng hợp tác (tài khoản không còn active)")
    if profile.user.status is UserStatus.BANNED or await fraud_guards.has_payout_hold(
        db, profile.user_id
    ):
        raise ConflictError(
            "Ký quỹ đang được giữ vì tài khoản còn việc chờ xem xét. Liên hệ hỗ trợ để biết thêm"
        )
    if profile.escrow_refund_requested_at is not None:
        raise ConflictError("Đã có yêu cầu hoàn ký quỹ đang chờ xử lý")
    if profile.escrow_balance <= 0:
        raise ConflictError("Số dư ký quỹ không đủ để hoàn")

    now = datetime.now(timezone.utc)
    scheduled = now + timedelta(days=settings.ESCROW_REFUND_DELAY_DAYS)
    profile.escrow_refund_requested_at = now
    profile.escrow_refund_scheduled_at = scheduled

    tx = EscrowTransaction(
        driver_id=profile.user_id,
        type=EscrowTransactionType.REFUND,
        amount=profile.escrow_balance,
        balance_after=profile.escrow_balance,
        note=f"Yêu cầu hoàn ký quỹ, dự kiến chi trả {scheduled.date().isoformat()}",
        scheduled_payout_date=scheduled,
    )
    db.add(tx)
    await db.commit()
    log_event(logger, "escrow_refund_requested", driver_id=str(profile.user_id))
    return tx


def _cancel(tx: EscrowTransaction, now: datetime, reason: str) -> None:
    tx.note = f"Huỷ lệnh hoàn {int(tx.amount):,}đ: {reason}".replace(",", ".")[:255]
    tx.amount = Decimal("0")
    tx.processed_at = now


async def _tell_accountant(
    db: AsyncSession, user: User, profile: DriverProfile, payout: Decimal
) -> None:
    from app.domains.payments import service as payments_service
    from app.domains.payments.banks import BANKS
    from app.domains.support import service as support_service
    from app.domains.support.constants import TicketCategory

    money = f"{int(payout):,}".replace(",", ".")
    if profile.bank_bin and profile.bank_account_no:
        to = (
            f"tới {BANKS.get(profile.bank_bin, profile.bank_bin)}, số {profile.bank_account_no}, "
            f"chủ tài khoản {profile.bank_account_name}"
        )
    else:
        to = "cho tài xế. Tài xế chưa khai tài khoản ngân hàng, cần hỏi lại"
    body = f"Chuyển {money}đ tiền hoàn ký quỹ {to}."
    balance = await payments_service.driver_balance(db, profile.user_id)
    if balance < 0:
        owed = f"{int(-balance):,}".replace(",", ".")
        body += f" Tài xế còn nợ GoAn {owed}đ hoa hồng, đối chiếu trước khi chuyển."
    await support_service.create_ticket(
        db,
        user=user,
        subject=f"Hoàn ký quỹ {money}đ",
        category=TicketCategory.PAYMENT,
        by_system=True,
        payout={"payout": "escrow_refund", "amount": str(payout)},
        body=body,
    )


async def process_due_refunds(db: AsyncSession, *, now: datetime | None = None) -> int:
    from app.domains.fraud import guards as fraud_guards

    now = now or datetime.now(timezone.utc)
    stmt = (
        select(EscrowTransaction)
        .where(
            EscrowTransaction.type == EscrowTransactionType.REFUND,
            EscrowTransaction.processed_at.is_(None),
            EscrowTransaction.scheduled_payout_date <= now,
        )
        .order_by(EscrowTransaction.driver_id)
        .with_for_update(skip_locked=True)
    )
    processed = 0
    for tx in (await db.execute(stmt)).scalars().all():
        profile = await users_repo.lock_driver_profile(db, tx.driver_id)
        user = await db.get(User, tx.driver_id)
        if profile is None or user is None:
            continue
        if user.status is not UserStatus.BANNED and await fraud_guards.has_payout_hold(
            db, tx.driver_id
        ):
            continue
        requested = profile.escrow_refund_requested_at
        profile.escrow_refund_requested_at = None
        profile.escrow_refund_scheduled_at = None
        if user.status is UserStatus.ACTIVE:
            _cancel(tx, now, "tài xế đã hoạt động trở lại")
        elif user.status is UserStatus.BANNED or requested is None:
            _cancel(tx, now, "quỹ đang bị giữ chờ xem xét")
        elif profile.escrow_balance <= 0:
            _cancel(tx, now, "quỹ không còn số dư")
        else:
            payout = min(tx.amount, profile.escrow_balance)
            profile.escrow_balance = vnd(profile.escrow_balance - payout)
            tx.amount = payout
            tx.processed_at = now
            processed += 1
            await _tell_accountant(db, user, profile, payout)
        tx.balance_after = profile.escrow_balance
    await db.commit()
    return processed


async def lock_escrow_for_review(db: AsyncSession, profile: DriverProfile, reason: str) -> None:
    await _lock(db, profile)
    profile.escrow_refund_requested_at = None
    profile.escrow_refund_scheduled_at = None
    waiting = await db.scalars(
        select(EscrowTransaction).where(
            EscrowTransaction.driver_id == profile.user_id,
            EscrowTransaction.type == EscrowTransactionType.REFUND,
            EscrowTransaction.processed_at.is_(None),
        )
    )
    for tx in waiting:
        _cancel(tx, datetime.now(timezone.utc), reason)
    db.add(
        EscrowTransaction(
            driver_id=profile.user_id,
            type=EscrowTransactionType.PENALTY_DEDUCTION,
            amount=Decimal("0"),
            balance_after=profile.escrow_balance,
            note=f"Giữ quỹ chờ admin review: {reason}",
        )
    )
    await db.flush()
