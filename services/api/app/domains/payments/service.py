import logging
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import (
    SETTLED_TRIP_STATUSES,
    EscrowTransactionType,
    PaymentMethod,
    PaymentStatus,
    WalletTransactionType,
)
from app.core.exceptions import AppError, ConflictError
from app.core.logging import log_event
from app.core.money import vnd
from app.domains.escrow.models import EscrowTransaction
from app.domains.payments.gateway import get_payment_gateway
from app.domains.payments.models import (
    DriverWallet,
    Payment,
    ReconciliationReport,
    WalletTransaction,
)
from app.domains.trips.models import Trip

logger = logging.getLogger("goan.payments")


async def get_or_create_wallet(
    db: AsyncSession, driver_id: uuid.UUID, *, lock: bool = False
) -> DriverWallet:
    await db.flush()
    wallet = await db.get(
        DriverWallet, driver_id, with_for_update=lock or None, populate_existing=lock
    )
    if wallet is None:
        try:
            async with db.begin_nested():
                wallet = DriverWallet(driver_id=driver_id)
                db.add(wallet)
        except IntegrityError:
            wallet = await db.get_one(DriverWallet, driver_id, with_for_update=lock or None)
    return wallet


async def charge_trip(
    db: AsyncSession,
    trip: Trip,
    *,
    amount: Decimal,
    method: PaymentMethod = PaymentMethod.IN_APP_CARD,
    idempotency_key: str | None = None,
) -> Payment:
    existing = (
        await db.execute(
            select(Payment).where(
                Payment.trip_id == trip.id, Payment.status == PaymentStatus.COMPLETED
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    if method is PaymentMethod.CASH_DISABLED:
        raise AppError("Không hỗ trợ tiền mặt")
    if method is PaymentMethod.CASH_TO_DRIVER:
        payment = Payment(
            trip_id=trip.id,
            rider_id=trip.rider_id,
            amount=vnd(amount),
            method=method,
            status=PaymentStatus.COMPLETED,
            gateway_reference="cash-to-driver",
            idempotency_key=idempotency_key,
        )
        db.add(payment)
        await db.flush()
        return payment

    amount = vnd(amount)
    payment = Payment(
        trip_id=trip.id,
        rider_id=trip.rider_id,
        amount=amount,
        method=method,
        status=PaymentStatus.PENDING,
        idempotency_key=idempotency_key,
    )
    db.add(payment)
    await db.flush()

    result = await get_payment_gateway().charge(str(trip.rider_id), amount, str(trip.id))
    payment.status = PaymentStatus.COMPLETED if result.success else PaymentStatus.FAILED
    payment.gateway_reference = result.reference
    await db.flush()
    log_event(
        logger,
        "trip_charged",
        trip_id=str(trip.id),
        amount=str(amount),
        status=payment.status.value,
    )
    return payment


async def credit_driver_wallet(
    db: AsyncSession, driver_id: uuid.UUID, amount: Decimal, *, trip_id: uuid.UUID | None = None
) -> WalletTransaction:
    amount = vnd(amount)
    wallet = await get_or_create_wallet(db, driver_id, lock=True)
    wallet.pending_balance = vnd(wallet.pending_balance + amount)
    tx = WalletTransaction(
        driver_id=driver_id,
        trip_id=trip_id,
        type=WalletTransactionType.TRIP_PAYOUT,
        amount=amount,
        available_at=datetime.now(timezone.utc) + timedelta(hours=settings.WALLET_HOLD_HOURS),
    )
    db.add(tx)
    await db.flush()
    return tx


async def credit_driver_incentive(
    db: AsyncSession, driver_id: uuid.UUID, amount: Decimal, *, trip_id: uuid.UUID | None = None
) -> WalletTransaction:
    amount = vnd(amount)
    wallet = await get_or_create_wallet(db, driver_id, lock=True)
    wallet.pending_balance = vnd(wallet.pending_balance + amount)
    tx = WalletTransaction(
        driver_id=driver_id,
        trip_id=trip_id,
        type=WalletTransactionType.INCENTIVE,
        amount=amount,
        available_at=datetime.now(timezone.utc) + timedelta(hours=settings.WALLET_HOLD_HOURS),
    )
    db.add(tx)
    await db.flush()
    return tx


async def record_cash_collected(
    db: AsyncSession, driver_id: uuid.UUID, amount: Decimal, *, trip_id: uuid.UUID
) -> WalletTransaction | None:
    amount = vnd(amount)
    if amount <= 0:
        return None
    wallet = await get_or_create_wallet(db, driver_id, lock=True)
    wallet.available_balance = vnd(wallet.available_balance - amount)
    tx = WalletTransaction(
        driver_id=driver_id,
        trip_id=trip_id,
        type=WalletTransactionType.CASH_COLLECTED,
        amount=amount,
        released=True,
    )
    db.add(tx)
    await db.flush()
    return tx


async def settle_driver_debt(
    db: AsyncSession, driver_id: uuid.UUID, amount: Decimal
) -> WalletTransaction:
    amount = vnd(amount)
    if amount <= 0:
        raise AppError("Số tiền nộp phải lớn hơn 0")
    wallet = await get_or_create_wallet(db, driver_id, lock=True)
    wallet.available_balance = vnd(wallet.available_balance + amount)
    tx = WalletTransaction(
        driver_id=driver_id,
        type=WalletTransactionType.DEBT_SETTLEMENT,
        amount=amount,
        released=True,
    )
    db.add(tx)
    await db.flush()
    return tx


async def driver_balance(db: AsyncSession, driver_id: uuid.UUID) -> Decimal:
    wallet = await db.get(DriverWallet, driver_id)
    if wallet is None:
        return Decimal("0")
    return vnd(wallet.available_balance + wallet.pending_balance)


async def release_pending_balances(db: AsyncSession, *, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    stmt = select(WalletTransaction).where(
        WalletTransaction.type.in_(
            (WalletTransactionType.TRIP_PAYOUT, WalletTransactionType.INCENTIVE)
        ),
        WalletTransaction.released.is_(False),
        WalletTransaction.available_at <= now,
    )
    stmt = stmt.order_by(WalletTransaction.driver_id).with_for_update(skip_locked=True)
    released = 0
    for tx in (await db.execute(stmt)).scalars().all():
        wallet = await get_or_create_wallet(db, tx.driver_id, lock=True)
        wallet.pending_balance = vnd(wallet.pending_balance - tx.amount)
        wallet.available_balance = vnd(wallet.available_balance + tx.amount)
        tx.released = True
        released += 1
    await db.commit()
    log_event(logger, "wallet_pending_released", count=released)
    return released


async def withdraw(db: AsyncSession, driver_id: uuid.UUID, amount: Decimal) -> WalletTransaction:
    amount = vnd(amount)
    if amount <= 0:
        raise AppError("Số tiền rút phải lớn hơn 0")
    from app.domains.fraud import guards as fraud_guards

    if settings.WITHDRAW_BLOCK_ON_OPEN_INCIDENT and await fraud_guards.has_payout_hold(
        db, driver_id
    ):
        raise ConflictError(
            "Tài khoản đang được kiểm tra một giao dịch bất thường. Rút tiền mở lại sau khi "
            "bộ phận vận hành xác minh xong (thường trong 24 giờ)."
        )
    wallet = await get_or_create_wallet(db, driver_id)
    await db.flush()
    result = await db.execute(
        update(DriverWallet)
        .where(DriverWallet.driver_id == driver_id, DriverWallet.available_balance >= amount)
        .values(available_balance=DriverWallet.available_balance - amount)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise ConflictError("Số dư khả dụng không đủ")
    await db.refresh(wallet)
    tx = WalletTransaction(
        driver_id=driver_id,
        type=WalletTransactionType.PAYOUT_WITHDRAWAL,
        amount=amount,
        released=True,
    )
    db.add(tx)
    await db.commit()
    log_event(logger, "wallet_withdrawn", driver_id=str(driver_id), amount=str(amount))
    return tx


async def run_daily_reconciliation(
    db: AsyncSession, report_date: date | None = None
) -> ReconciliationReport:
    tz = ZoneInfo(settings.LOCAL_TZ)
    report_date = report_date or (datetime.now(tz).date() - timedelta(days=1))
    start = datetime.combine(report_date, time.min, tzinfo=tz).astimezone(timezone.utc)
    end = start + timedelta(days=1)

    trips_row = (
        await db.execute(
            select(
                func.count(Trip.id),
                func.coalesce(func.sum(Trip.final_fare), 0),
                func.coalesce(func.sum(Trip.driver_payout), 0),
            ).where(
                Trip.status.in_(SETTLED_TRIP_STATUSES),
                Trip.completed_at >= start,
                Trip.completed_at < end,
            )
        )
    ).one()
    total_trips, total_fare, total_payout = int(trips_row[0]), vnd(trips_row[1]), vnd(trips_row[2])

    total_payments = vnd(
        (
            await db.execute(
                select(func.coalesce(func.sum(Payment.amount), 0)).where(
                    Payment.status == PaymentStatus.COMPLETED,
                    Payment.created_at >= start,
                    Payment.created_at < end,
                )
            )
        ).scalar_one()
    )
    total_wallet_credit = vnd(
        (
            await db.execute(
                select(func.coalesce(func.sum(WalletTransaction.amount), 0)).where(
                    WalletTransaction.type == WalletTransactionType.TRIP_PAYOUT,
                    WalletTransaction.created_at >= start,
                    WalletTransaction.created_at < end,
                )
            )
        ).scalar_one()
    )
    total_escrow_accrual = vnd(
        (
            await db.execute(
                select(func.coalesce(func.sum(EscrowTransaction.amount), 0)).where(
                    EscrowTransaction.type == EscrowTransactionType.ACCRUAL,
                    EscrowTransaction.created_at >= start,
                    EscrowTransaction.created_at < end,
                )
            )
        ).scalar_one()
    )

    total_cancellation_fee = vnd(
        (
            await db.execute(
                select(func.coalesce(func.sum(Trip.cancellation_fee), 0)).where(
                    Trip.cancellation_fee > 0,
                    Trip.cancelled_at >= start,
                    Trip.cancelled_at < end,
                )
            )
        ).scalar_one()
    )

    total_discount = vnd(
        (
            await db.execute(
                select(func.coalesce(func.sum(Trip.discount_amount), 0)).where(
                    Trip.status.in_(SETTLED_TRIP_STATUSES),
                    Trip.completed_at >= start,
                    Trip.completed_at < end,
                )
            )
        ).scalar_one()
    )

    fare_diff = vnd(total_fare + total_cancellation_fee - total_discount - total_payments)
    payout_diff = vnd(
        total_payout + total_cancellation_fee - total_wallet_credit - total_escrow_accrual
    )

    report = (
        await db.execute(
            select(ReconciliationReport).where(ReconciliationReport.report_date == report_date)
        )
    ).scalar_one_or_none() or ReconciliationReport(report_date=report_date)

    report.total_trips = total_trips
    report.total_final_fare = total_fare
    report.total_payments = total_payments
    report.total_driver_payout = total_payout
    report.total_wallet_credit = total_wallet_credit
    report.total_escrow_accrual = total_escrow_accrual
    report.total_cancellation_fee = total_cancellation_fee
    report.fare_payment_diff = fare_diff
    report.payout_wallet_diff = payout_diff
    report.balanced = fare_diff == 0 and payout_diff == 0
    report.details = {
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "total_discount": str(total_discount),
    }
    db.add(report)
    await db.commit()
    log_event(
        logger,
        "reconciliation_done",
        report_date=report_date.isoformat(),
        balanced=report.balanced,
        cancellation_fee=str(total_cancellation_fee),
    )
    return report
