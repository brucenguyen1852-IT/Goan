"""Hợp đồng hợp tác: ký đúng họ tên, đúng phiên bản; chưa ký thì không bật nhận chuyến."""

import pytest

from app.config import get_settings
from app.core.exceptions import AppError, ConflictError
from app.domains.contracts import content
from app.domains.contracts import service as contracts_service
from app.domains.users import service as users_service
from tests.conftest import create_driver
from tests.fakes import FakeRedis


async def test_ky_sai_ho_ten_bi_tu_choi(db):
    driver, _ = await create_driver(db, online=False)
    with pytest.raises(AppError, match="trùng họ tên"):
        await contracts_service.sign(
            db,
            driver,
            version=content.current_version(),
            signer_name="Nguyễn Văn Khác",
            agree=True,
            ip_address=None,
            user_agent=None,
        )


async def test_ky_khong_phan_biet_dau_va_hoa_thuong_va_ky_lai_khong_tao_dong_moi(db):
    driver, _ = await create_driver(db, online=False)  # họ tên: "Tài Xế Test"
    first = await contracts_service.sign(
        db,
        driver,
        version=content.current_version(),
        signer_name="  tai xe   TEST ",
        agree=True,
        ip_address="1.2.3.4",
        user_agent="pytest",
    )
    again = await contracts_service.sign(
        db,
        driver,
        version=content.current_version(),
        signer_name="Tài Xế Test",
        agree=True,
        ip_address=None,
        user_agent=None,
    )
    assert first.id == again.id
    assert first.content_sha256 == content.content_sha256()
    assert await contracts_service.has_signed_current(db, driver.id)


async def test_phai_dong_y_va_dung_phien_ban(db):
    driver, _ = await create_driver(db, online=False)
    with pytest.raises(AppError, match="đồng ý"):
        await contracts_service.sign(
            db,
            driver,
            version=content.current_version(),
            signer_name="Tài Xế Test",
            agree=False,
            ip_address=None,
            user_agent=None,
        )
    with pytest.raises(ConflictError, match="phiên bản mới"):
        await contracts_service.sign(
            db,
            driver,
            version="2000.01",
            signer_name="Tài Xế Test",
            agree=True,
            ip_address=None,
            user_agent=None,
        )


async def test_chua_ky_thi_khong_bat_nhan_chuyen(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "DRIVER_CONTRACT_REQUIRED", True)
    driver, profile = await create_driver(db, online=False)
    with pytest.raises(ConflictError, match="hợp đồng"):
        await users_service.go_online(db, FakeRedis(), profile, 16.06, 108.22)

    await contracts_service.sign(
        db,
        driver,
        version=content.current_version(),
        signer_name="Tài Xế Test",
        agree=True,
        ip_address=None,
        user_agent=None,
    )
    token = await users_service.go_online(db, FakeRedis(), profile, 16.06, 108.22)
    assert token
