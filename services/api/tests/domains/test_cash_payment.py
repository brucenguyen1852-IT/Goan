"""Khách trả thẳng tài xế (tiền mặt/chuyển khoản): tài xế cầm tiền, phần GoAn thành công nợ."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.constants import (
    DriverApprovalStatus,
    PaymentMethod,
    TripStatus,
    WalletTransactionType,
)
from app.core.exceptions import ConflictError
from app.domains.payments import service as payments_service
from app.domains.payments.models import DriverWallet, Payment, WalletTransaction
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from app.domains.users import service as users_service
from tests.conftest import create_driver, create_rider, create_trip
from tests.domains.test_iam import staff_headers


@pytest.fixture
def cash(monkeypatch):
    monkeypatch.setattr(settings, "PAYMENT_MODE", "cash_to_driver")


async def _done_trip(db, rider, driver):
    trip = await create_trip(
        db,
        rider,
        driver,
        status=TripStatus.IN_PROGRESS,
        qr_verified=True,
        started_at=datetime.now(timezone.utc) - timedelta(minutes=20),
    )
    now = datetime.now(timezone.utc)
    await trips_repo.add_gps_log(db, trip.id, 10.776, 106.700, now)
    await trips_repo.add_gps_log(db, trip.id, 10.800, 106.660, now + timedelta(seconds=1))
    await db.commit()
    return await trips_service.complete_trip(db, trip, driver, lat=10.800, lng=106.660)


async def test_tai_xe_cam_tien_khach_va_vi_the_hien_dung_cong_no(db, cash):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    result = await _done_trip(db, rider, driver)

    payment = (await db.execute(select(Payment))).scalar_one()
    assert (
        payment.method is PaymentMethod.CASH_TO_DRIVER and payment.amount == result.fare.final_fare
    )
    types = {t.type for t in (await db.execute(select(WalletTransaction))).scalars()}
    assert WalletTransactionType.CASH_COLLECTED in types

    # Ví: phần tài xế − tiền đã cầm = âm đúng phần nền tảng giữ lại.
    balance = await payments_service.driver_balance(db, driver.id)
    assert balance == result.driver_actual_payout - result.fare.final_fare
    assert balance < 0


async def test_no_qua_han_muc_thi_khong_bat_nhan_chuyen_duoc_nop_tien_xong_thi_duoc(
    db, cash, fake_redis
):
    driver, profile = await create_driver(db, online=False)
    db.add(
        DriverWallet(
            driver_id=driver.id,
            available_balance=-(settings.DRIVER_CASH_DEBT_LIMIT + 1),
            pending_balance=Decimal("0"),
        )
    )
    await db.commit()
    with pytest.raises(ConflictError, match="nợ GoAn"):
        await users_service.go_online(db, fake_redis, profile, 10.776, 106.700)
    await payments_service.settle_driver_debt(db, driver.id, settings.DRIVER_CASH_DEBT_LIMIT)
    await db.commit()
    await users_service.go_online(db, fake_redis, profile, 10.776, 106.700)


async def test_huy_chuyen_khi_tra_tien_mat_khong_thu_duoc_phi(db, cash):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver)
    trip.matched_at = datetime.now(timezone.utc) - timedelta(minutes=20)
    await db.commit()
    await trips_service.cancel_trip(db, trip, rider, "đổi ý")
    assert trip.cancellation_fee == Decimal("0")


async def test_tai_xe_chua_duoc_duyet_khong_bat_nhan_chuyen(db, fake_redis, monkeypatch):
    monkeypatch.setattr(settings, "DRIVER_APPROVAL_REQUIRED", True)
    driver, profile = await create_driver(db, online=False)
    profile.approval_status = DriverApprovalStatus.PENDING
    await db.commit()
    with pytest.raises(ConflictError, match="chờ GoAn duyệt"):
        await users_service.go_online(db, fake_redis, profile, 10.776, 106.700)
    profile.approval_status = DriverApprovalStatus.APPROVED
    await db.commit()
    await users_service.go_online(db, fake_redis, profile, 10.776, 106.700)


@pytest.mark.api
async def test_console_xem_cong_no_va_ghi_nhan_nop_tien(db, api_client, cash):
    driver, _ = await create_driver(db, phone="0922000111")
    db.add(
        DriverWallet(
            driver_id=driver.id, available_balance=Decimal("-80000"), pending_balance=Decimal("0")
        )
    )
    await db.commit()
    headers = await staff_headers(db, api_client, roles=["finance_accountant"])
    rows = (await api_client.get("/api/v1/ops/finance/driver-balances", headers=headers)).json()
    assert rows[0]["owes"] == "80000" and "0922000111" not in str(rows)
    r = await api_client.post(
        f"/api/v1/ops/finance/drivers/{driver.id}/settle",
        headers=headers,
        json={"amount": "80000", "note": "nộp tiền mặt tại văn phòng"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["owes"] == "0"
