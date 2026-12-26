"""Tài khoản thử và lúc bật SMS thật."""

import pytest
from sqlalchemy import select

from app.core.constants import DriverApprovalStatus, OnlineStatus, UserStatus
from app.domains.users.models import DriverProfile, User
from scripts import seed_test_accounts as seed
from tests.conftest import create_driver, create_rider

pytestmark = pytest.mark.security


async def test_bat_sms_that_thi_go_tai_khoan_thu_va_tra_lai_so(db):
    """Số thử có thể là của người thật: để nguyên thì họ nhận mã và vào tài khoản tài xế đã kích hoạt."""
    rider = await create_rider(db, phone=seed.RIDER[0])
    rider.vehicle_plate = seed.TEST_PLATE
    driver, profile = await create_driver(db, phone=seed.DRIVER[0])
    profile.license_number = seed.TEST_LICENSE  # tên đã bị sửa trong app vẫn phải nhận ra
    await db.commit()

    assert await seed.retire(db) == 2

    phones = (seed.RIDER[0], seed.DRIVER[0])
    assert (await db.scalars(select(User).where(User.phone.in_(phones)))).all() == []
    assert rider.status is driver.status is UserStatus.BANNED
    assert profile.online_status is OnlineStatus.OFFLINE
    assert profile.approval_status is DriverApprovalStatus.REJECTED


async def test_nguoi_that_dang_ky_lai_so_do_thi_khong_bi_khoa(db):
    """Script chạy sau mỗi lần triển khai, nên không được đụng tới người thật dùng số này về sau."""
    real, _ = await create_driver(db, phone=seed.DRIVER[0])

    assert await seed.retire(db) == 0
    assert real.phone == seed.DRIVER[0]
    assert real.status is UserStatus.ACTIVE


async def test_dang_gui_sms_that_thi_khong_tao_tai_khoan_thu(db, monkeypatch):
    class _Session:
        async def __aenter__(self):
            return db

        async def __aexit__(self, *_):
            return None

    monkeypatch.setattr(seed, "SessionFactory", _Session)
    monkeypatch.setattr(seed.settings, "SMS_PROVIDER", "esms")

    await seed.main()

    assert (await db.scalars(select(DriverProfile))).all() == []
