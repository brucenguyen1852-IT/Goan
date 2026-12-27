"""Escrow (SPEC 8): trích 15% payout, dừng khi đạt định mức, phạt cho phép âm số dư."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.constants import (
    EscrowStatus,
    EscrowTransactionType,
    FraudReviewStatus,
    FraudType,
    UserStatus,
)
from app.core.exceptions import ConflictError
from app.domains.escrow import service as escrow_service
from app.domains.escrow.models import EscrowTransaction
from app.domains.fraud import guards as fraud_guards
from app.domains.support.models import SupportTicket
from tests.conftest import create_driver


async def test_accrue_deducts_15_percent_of_driver_payout(db):
    _, profile = await create_driver(db)
    actual = await escrow_service.accrue(db, profile, Decimal("184440"))
    await db.commit()

    assert actual == Decimal("156774")  # 184.440 - 15%
    assert profile.escrow_balance == Decimal("27666")
    assert profile.escrow_status is EscrowStatus.ACCUMULATING

    tx = (await db.execute(select(EscrowTransaction))).scalar_one()
    assert tx.type is EscrowTransactionType.ACCRUAL
    assert tx.amount == Decimal("27666")
    assert tx.balance_after == Decimal("27666")


async def test_accrue_stops_at_target_and_marks_fulfilled(db):
    _, profile = await create_driver(db, escrow_balance=Decimal("2990000"))
    actual = await escrow_service.accrue(db, profile, Decimal("200000"))
    await db.commit()

    # Chỉ trích đủ phần còn thiếu 10.000đ, phần dư trả lại tài xế ngay.
    assert profile.escrow_balance == Decimal("3000000")
    assert profile.escrow_status is EscrowStatus.FULFILLED
    assert actual == Decimal("190000")


async def test_fulfilled_driver_receives_full_payout(db):
    _, profile = await create_driver(db, escrow_balance=Decimal("3000000"))
    profile.escrow_status = EscrowStatus.FULFILLED
    actual = await escrow_service.accrue(db, profile, Decimal("150000"))
    assert actual == Decimal("150000")
    assert profile.escrow_balance == Decimal("3000000")


async def test_penalize_allows_negative_balance_without_raising(db):
    _, profile = await create_driver(db, escrow_balance=Decimal("50000"))
    balance = await escrow_service.penalize(db, profile, Decimal("120000"), note="Phạt chạy vòng")
    await db.commit()

    assert balance == Decimal("-70000")
    assert profile.escrow_balance == Decimal("-70000")
    tx = (
        await db.execute(
            select(EscrowTransaction).where(
                EscrowTransaction.type == EscrowTransactionType.PENALTY_DEDUCTION
            )
        )
    ).scalar_one()
    assert tx.amount == Decimal("120000")


async def test_refund_requires_driver_to_stop_cooperating(db):
    user, profile = await create_driver(db, escrow_balance=Decimal("1000000"))
    profile.user = user
    with pytest.raises(ConflictError):
        await escrow_service.request_refund(db, profile)


async def test_refund_schedules_payout_after_delay(db):
    user, profile = await create_driver(db, escrow_balance=Decimal("1000000"))
    user.status = UserStatus.SUSPENDED
    profile.user = user
    await db.commit()

    tx = await escrow_service.request_refund(db, profile)
    assert tx.type is EscrowTransactionType.REFUND
    assert tx.scheduled_payout_date is not None
    assert profile.escrow_refund_requested_at is not None
    assert (tx.scheduled_payout_date - profile.escrow_refund_requested_at).days == 45
    assert profile.escrow_balance == Decimal("1000000")  # chỉ giảm khi thực chi

    processed = await escrow_service.process_due_refunds(db, now=tx.scheduled_payout_date)
    assert processed == 1
    assert profile.escrow_balance == Decimal("0")


async def _yeu_cau_hoan(db, balance="1000000"):
    user, profile = await create_driver(db, escrow_balance=Decimal(balance))
    user.status = UserStatus.SUSPENDED
    profile.user = user
    await db.commit()
    return user, profile, await escrow_service.request_refund(db, profile)


@pytest.mark.money
async def test_hoan_quy_den_han_thi_mo_phieu_cho_ke_toan(db):
    """Đỏ khi sổ ghi đã chi mà không ai được báo đi chuyển tiền: tài xế mất trắng tiền ký quỹ."""
    _, _, tx = await _yeu_cau_hoan(db)
    await escrow_service.process_due_refunds(db, now=tx.scheduled_payout_date)
    ticket = (await db.execute(select(SupportTicket))).scalar_one()
    assert ticket.subject == "Hoàn ký quỹ 1.000.000đ"
    # Job chạy lại không được chi lần hai.
    assert await escrow_service.process_due_refunds(db, now=tx.scheduled_payout_date) == 0
    assert len((await db.execute(select(SupportTicket))).scalars().all()) == 1


@pytest.mark.money
async def test_giu_quy_vi_gian_lan_thi_lenh_hoan_dang_cho_bi_huy(db):
    """Trước đây chỉ xoá mốc trên hồ sơ, lệnh hoàn cũ vẫn nằm đó và đến hạn là tự chi."""
    _, profile, tx = await _yeu_cau_hoan(db)
    due = tx.scheduled_payout_date
    await escrow_service.lock_escrow_for_review(db, profile, reason="ghost_trip")
    await db.commit()
    assert await escrow_service.process_due_refunds(db, now=due) == 0
    assert profile.escrow_balance == Decimal("1000000")
    assert tx.amount == Decimal("0") and "1.000.000đ" in tx.note


@pytest.mark.money
async def test_tai_xe_chay_lai_thi_khong_bi_rut_sach_quy(db):
    """45 ngày sau tài xế đã được mở khoá và đang chạy: quỹ phải còn nguyên."""
    user, profile, tx = await _yeu_cau_hoan(db)
    user.status = UserStatus.ACTIVE
    await db.commit()
    assert await escrow_service.process_due_refunds(db, now=tx.scheduled_payout_date) == 0
    assert profile.escrow_balance == Decimal("1000000")
    assert profile.escrow_refund_requested_at is None  # sau này ngưng thật vẫn yêu cầu lại được


@pytest.mark.money
async def test_quy_am_thi_lenh_hoan_khong_xoa_no(db):
    """min(số yêu cầu, số dư âm) từng cho ra số chi âm, tức là cộng ngược quỹ về 0."""
    _, profile, tx = await _yeu_cau_hoan(db, "100000")
    await escrow_service.penalize(db, profile, Decimal("300000"), note="Phạt")
    await db.commit()
    assert await escrow_service.process_due_refunds(db, now=tx.scheduled_payout_date) == 0
    assert profile.escrow_balance == Decimal("-200000")


@pytest.mark.money
async def test_con_nghi_van_thi_chua_cho_hoan_quy(db):
    """Đỏ khi người đang bị xem xét rút được quỹ trước lúc có kết luận."""
    user, profile, tx = await _yeu_cau_hoan(db)
    review = await fraud_guards.open_review(
        db, driver_id=user.id, kind=FraudType.COLLUSION, reason="Nghi vấn", score=0.7
    )
    await db.commit()
    assert await escrow_service.process_due_refunds(db, now=tx.scheduled_payout_date) == 0
    assert tx.processed_at is None and profile.escrow_balance == Decimal("1000000")
    # Xem xong và không có gì thì lần quét sau chi bình thường.
    review.status = FraudReviewStatus.CLEARED
    await db.commit()
    assert await escrow_service.process_due_refunds(db, now=tx.scheduled_payout_date) == 1
