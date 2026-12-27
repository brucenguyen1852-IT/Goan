"""Escrow service (SPEC 8) — ký quỹ luỹ tiến, tài xế không đóng tiền trước.

Các hàm ở đây KHÔNG commit: chúng chạy bên trong transaction của caller
(vd: hoàn tất chuyến) để đảm bảo rollback trọn vẹn khi có bước lỗi.
"""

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
    """Khoá dòng rồi đọc lại số dư: phạt, trích quỹ và chi hoàn cùng lúc không được đè lên nhau."""
    await users_repo.lock_driver_profile(db, profile.user_id)


async def accrue(
    db: AsyncSession,
    profile: DriverProfile,
    driver_payout: Decimal,
    *,
    trip_id: uuid.UUID | None = None,
) -> Decimal:
    """Trích 15% driver_payout vào quỹ cho tới khi đạt định mức.

    Trả về số tiền thực nhận (actual_payout) để cộng vào ví tài xế.
    """
    driver_payout = vnd(driver_payout)
    await _lock(db, profile)
    if profile.escrow_status is not EscrowStatus.ACCUMULATING:
        return driver_payout

    deduction = vnd(driver_payout * settings.ESCROW_ACCRUAL_RATE)
    # Không trích vượt định mức: phần dư trả lại cho tài xế ngay trong chuyến này.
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
    """Trừ quỹ do gian lận. Cho phép âm số dư (ghi nhận công nợ), không raise (SPEC 8)."""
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
    """Hoàn quỹ chỉ khi tài xế ngưng hợp tác; giải ngân sau 45-60 ngày (SPEC 8)."""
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
        balance_after=profile.escrow_balance,  # chỉ giảm khi thực sự chi trả
        note=f"Yêu cầu hoàn ký quỹ, dự kiến chi trả {scheduled.date().isoformat()}",
        scheduled_payout_date=scheduled,
    )
    db.add(tx)
    await db.commit()
    log_event(logger, "escrow_refund_requested", driver_id=str(profile.user_id))
    return tx


def _cancel(tx: EscrowTransaction, now: datetime, reason: str) -> None:
    """Đóng lệnh hoàn mà không chi: giữ dòng làm dấu vết, số tiền về 0 để không ai cộng nhầm."""
    tx.note = f"Huỷ lệnh hoàn {int(tx.amount):,}đ: {reason}".replace(",", ".")[:255]
    tx.amount = Decimal("0")
    tx.processed_at = now


async def _tell_accountant(
    db: AsyncSession, user: User, profile: DriverProfile, payout: Decimal
) -> None:
    """GoAn chưa có cổng chi tự động: không mở phiếu thì sổ ghi đã chi mà không ai đi chuyển tiền."""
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
        body=body,
    )


async def process_due_refunds(db: AsyncSession, *, now: datetime | None = None) -> int:
    """Celery beat: chốt các yêu cầu hoàn quỹ đã đến hạn và giao kế toán chuyển tiền.

    45 ngày là đủ lâu để mọi thứ đổi khác: tài xế quay lại chạy, bị khoá, hoặc quỹ đã bị trừ âm. Vì
    vậy điều kiện được xét lại lúc chi chứ không tin vào lúc yêu cầu.
    """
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
            continue  # còn chờ người xem xét: để nguyên lệnh, lần quét sau xét lại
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
    """Gian lận nghiêm trọng: giữ toàn bộ quỹ, không hoàn tự động (SPEC 7.4)."""
    await _lock(db, profile)
    profile.escrow_refund_requested_at = None
    profile.escrow_refund_scheduled_at = None
    # Xoá mốc trên hồ sơ mà quên lệnh hoàn đang chờ thì đến hạn quỹ vẫn tự chi.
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
