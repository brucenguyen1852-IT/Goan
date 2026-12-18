"""Thưởng tài xế: kỳ theo giờ Việt Nam, đạt mốc là cộng ví (pending), không thưởng trùng."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.core.constants import TripStatus, WalletTransactionType
from app.domains.incentives import service as incentives_service
from app.domains.incentives.models import IncentiveAward
from app.domains.payments import service as payments_service
from app.domains.payments.models import DriverWallet, WalletTransaction
from tests.conftest import create_driver, create_rider, create_trip


def test_ky_ngay_va_tuan_tinh_theo_gio_viet_nam():
    # 23:30 UTC ngày 12/12 = 06:30 sáng 13/12 giờ Việt Nam (Chủ nhật).
    now = datetime(2026, 12, 12, 23, 30, tzinfo=timezone.utc)
    day = incentives_service.day_period(now)
    assert day.key == "2026-12-13"
    assert day.start == datetime(2026, 12, 12, 17, 0, tzinfo=timezone.utc)
    week = incentives_service.week_period(now)
    assert week.start == datetime(2026, 12, 6, 17, 0, tzinfo=timezone.utc)  # thứ Hai 07/12 00:00 VN
    assert week.key == "2026-W50"


_seq = iter(range(10_000))


async def _completed_trips(db, rider, driver, n: int, when: datetime):
    # Mỗi chuyến một khách khác: thưởng chỉ tính tối đa 2 chuyến/khách/kỳ (chống thông đồng).
    for _ in range(n):
        rider = await create_rider(db, phone=f"0977{next(_seq):06d}")
        trip = await create_trip(db, rider, driver, status=TripStatus.COMPLETED)
        trip.completed_at = when
        trip.final_fare = Decimal("100000")
    await db.commit()


async def test_du_5_chuyen_trong_ngay_thi_duoc_thuong_mot_lan(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    now = datetime.now(timezone.utc)
    await _completed_trips(db, rider, driver, 4, now)
    assert await incentives_service.evaluate(db, driver.id, now=now) == []

    await _completed_trips(db, rider, driver, 1, now)
    awards = await incentives_service.evaluate(db, driver.id, now=now)
    await db.commit()
    assert [a.program_code for a in awards] == ["DAY_5"]

    # Gọi lại (chuyến thứ 6) không thưởng trùng.
    await _completed_trips(db, rider, driver, 1, now)
    assert await incentives_service.evaluate(db, driver.id, now=now) == []

    wallet = await db.get(DriverWallet, driver.id)
    assert wallet.pending_balance == Decimal("50000")
    tx = (await db.execute(select(WalletTransaction))).scalar_one()
    assert tx.type is WalletTransactionType.INCENTIVE

    # Hết 24 giờ: thưởng cũng được nhả sang khả dụng như thu nhập chuyến.
    await payments_service.release_pending_balances(db, now=now + timedelta(hours=25))
    await db.refresh(wallet)
    assert wallet.available_balance == Decimal("50000") and wallet.pending_balance == Decimal("0")


async def test_chuyen_ngay_hom_qua_khong_tinh_vao_hom_nay(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    now = datetime.now(timezone.utc)
    await _completed_trips(db, rider, driver, 5, now - timedelta(days=1, hours=1))
    awards = await incentives_service.evaluate(db, driver.id, now=now)
    assert "DAY_5" not in [a.program_code for a in awards]
    assert (
        await db.execute(select(IncentiveAward).where(IncentiveAward.program_code == "DAY_5"))
    ).first() is None
