"""Xoá tài khoản: gỡ sạch danh tính, giữ sổ sách, không xoá khi còn tiền treo."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.constants import OnlineStatus, TripStatus, UserStatus
from app.core.exceptions import ConflictError
from app.domains.onboarding import service as onboarding
from app.domains.onboarding.models import DriverApplication
from app.domains.payments.models import DriverWallet
from app.domains.places.models import SavedPlace
from app.domains.trips.models import Trip
from app.domains.users import erasure
from app.domains.users.models import User
from tests.conftest import create_driver, create_rider, create_trip
from tests.domains.test_iam import staff_headers

LY_DO = {"reason": "Đã gọi xác nhận với chủ tài khoản"}


@pytest.mark.security
async def test_xoa_khach_go_danh_tinh_nhung_giu_chuyen(db, api_client):
    khach = await create_rider(db)
    so_cu, khach.login_email, khach.email = khach.phone, "a@gmail.com", "a@gmail.com"
    khach.vehicle_plate = "43A-12345"
    chuyen = await create_trip(db, khach, status=TripStatus.COMPLETED)
    chuyen.passenger_phone = "0909999999"
    db.add(
        SavedPlace(user_id=khach.id, kind="home", label="Nhà", address="1 A", lat=16.0, lng=108.2)
    )
    await db.commit()

    h = await staff_headers(db, api_client, roles=["super_admin"])
    url = f"/api/v1/ops/users/{khach.id}/erase"
    assert (await api_client.get(url, headers=h)).json() == {"erased": False, "blockers": []}
    assert (await api_client.post(url, json={"reason": "x"}, headers=h)).status_code == 422
    assert (await api_client.post(url, json=LY_DO, headers=h)).status_code == 204

    await db.refresh(khach)
    con_lai = " ".join(str(getattr(khach, c.name)) for c in User.__table__.columns)
    for dau_vet in (so_cu, "a@gmail.com", "43A-12345"):
        assert dau_vet not in con_lai
    assert khach.status is UserStatus.BANNED
    assert (await db.execute(select(SavedPlace))).first() is None
    await db.refresh(chuyen)
    assert chuyen.rider_id == khach.id and chuyen.passenger_phone is None
    assert (await api_client.post(url, json=LY_DO, headers=h)).status_code == 409


@pytest.mark.security
async def test_chi_quan_tri_he_thong_xoa_duoc(db, api_client):
    khach = await create_rider(db)
    h = await staff_headers(db, api_client, roles=["ops_manager"])
    r = await api_client.post(f"/api/v1/ops/users/{khach.id}/erase", json=LY_DO, headers=h)
    assert r.status_code == 403


@pytest.mark.money
@pytest.mark.parametrize("so_du", [Decimal("50000"), Decimal("-50000")])
async def test_tai_xe_con_tien_treo_thi_khong_xoa(db, so_du):
    """Xoá rồi thì không còn ai để trả tiền, cũng không còn ai để đòi nợ."""
    tai_xe, _ = await create_driver(db)
    db.add(DriverWallet(driver_id=tai_xe.id, available_balance=so_du))
    await db.commit()
    with pytest.raises(ConflictError):
        await erasure.erase(db, tai_xe)
    assert not erasure.is_erased(tai_xe)


@pytest.mark.money
async def test_con_ky_quy_hoac_chuyen_dang_chay_thi_khong_xoa(db):
    tai_xe, _ = await create_driver(db, escrow_balance=Decimal("1000000"))
    khach = await create_rider(db)
    await create_trip(db, khach, tai_xe, status=TripStatus.IN_PROGRESS)
    assert len(await erasure.blockers(db, tai_xe)) == 2
    assert await erasure.blockers(db, khach) == ["còn chuyến chưa kết thúc"]


@pytest.mark.security
async def test_xoa_tai_xe_thi_giay_to_tren_dia_cung_mat(db, tmp_path, monkeypatch):
    monkeypatch.setattr(onboarding, "DOC_ROOT", tmp_path)
    tai_xe, ho_so = await create_driver(db)
    thu_muc = tmp_path / str(tai_xe.id)
    thu_muc.mkdir()
    (thu_muc / "id_front-1.jpg").write_bytes(b"cccd")
    ho_so.bank_account_no = "0123456789"
    db.add(
        DriverApplication(
            user_id=tai_xe.id,
            full_name="Tài Xế Test",
            email="t@gmail.com",
            national_id_enc="x",
            national_id_last4="2345",
            license_class="B2",
            license_number="123",
            license_years=3,
            area="Hải Châu",
            docs={},
            status="activated",
        )
    )
    await db.commit()
    await erasure.erase(db, tai_xe)
    await db.refresh(ho_so)
    assert not thu_muc.exists()
    assert (await db.execute(select(DriverApplication))).first() is None
    assert ho_so.bank_account_no is None and ho_so.ekyc_selfie_reference_url is None
    assert ho_so.online_status is OnlineStatus.OFFLINE
    assert (await db.execute(select(Trip))).first() is None
