"""Tài khoản nhận tiền, mã VietQR trả cước, và mã QR tài xế đưa quán/gara."""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.config import get_settings
from app.core.constants import PartnerType, TripStatus
from app.core.security import create_access_token
from app.domains.matching import service as matching
from app.domains.partners.models import Partner
from app.domains.payments.banks import crc16, vietqr_payload
from app.domains.payments.models import DriverWallet
from app.domains.support.models import SupportTicket
from app.domains.trips import service as trips_service
from app.domains.trips.schemas import TripCreate
from app.redis_client import DRIVER_GEO_KEY
from tests.conftest import create_driver, create_rider, create_trip
from tests.domains.test_iam import staff_headers

settings = get_settings()
BANK = {"bank_bin": "970436", "account_no": "0123 456.789", "account_name": "Tài Xế Test"}


def _head(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role.value)}"}


def _parse(payload: str) -> dict[str, str]:
    out, i = {}, 0
    while i < len(payload):
        tag, n = payload[i : i + 2], int(payload[i + 2 : i + 4])
        out[tag] = payload[i + 4 : i + 4 + n]
        i += 4 + n
    return out


@pytest.mark.money
def test_chuoi_vietqr_dung_chuan_va_dung_so_tien():
    """Đỏ khi mã quét ra sai tài khoản hoặc sai số tiền: khách chuyển nhầm là không đòi lại được."""
    assert crc16("123456789") == "29B1"  # giá trị mẫu của CRC-16/CCITT-FALSE
    payload = vietqr_payload("970436", "0123456789", Decimal("150000"), "GoAn chuyen A1B2C3")
    f = _parse(payload)
    assert f["54"] == "150000" and f["53"] == "704" and f["58"] == "VN"
    account = _parse(f["38"])
    assert account["00"] == "A000000727" and account["02"] == "QRIBFTTA"
    assert _parse(account["01"]) == {"00": "970436", "01": "0123456789"}
    assert _parse(f["62"])["08"] == "GoAn chuyen A1B2C3"
    assert crc16(payload[:-4]) == payload[-4:]


@pytest.fixture
def tien_mat(monkeypatch):
    monkeypatch.setattr(settings, "PAYMENT_MODE", "cash_to_driver")


async def _finished_trip(db, rider, driver):
    trip = await create_trip(db, rider, driver, status=TripStatus.COMPLETED)
    trip.final_fare = Decimal("180000")
    trip.discount_amount = Decimal("30000")
    trip.completed_at = datetime.now(timezone.utc)
    await db.commit()
    return trip


@pytest.mark.money
async def test_ma_tra_cuoc_dung_so_khach_phai_tra_sau_giam_gia(api_client, db, tien_mat):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _finished_trip(db, rider, driver)
    url = f"/api/v1/rider/trips/{trip.id}/transfer"
    assert (await api_client.get(url, headers=_head(rider))).json()["available"] is False
    r = await api_client.put(
        "/api/v1/driver/drivers/me/bank-account", json=BANK, headers=_head(driver)
    )
    assert r.status_code == 200, r.text
    assert r.json()["account_no"] == "0123456789"
    assert r.json()["account_name"] == "TAI XE TEST" and r.json()["name_matches"] is True
    body = (await api_client.get(url, headers=_head(rider))).json()
    assert body["available"] is True
    assert body["amount"] == "150000"
    assert body["qr_image"].startswith("data:image/png;base64,")


@pytest.mark.security
async def test_nguoi_ngoai_va_chuyen_cu_khong_xem_duoc_so_tai_khoan(api_client, db, tien_mat):
    rider = await create_rider(db)
    driver, profile = await create_driver(db)
    profile.bank_bin, profile.bank_account_no, profile.bank_account_name = (
        "970436",
        "0123456789",
        "A B C",
    )
    trip = await _finished_trip(db, rider, driver)
    url = f"/api/v1/trips/{trip.id}/transfer"
    other = await create_rider(db, phone="0900000008")
    assert (await api_client.get(url, headers=_head(other))).status_code == 403
    trip.completed_at = datetime.now(timezone.utc) - timedelta(days=1)
    await db.commit()
    body = (await api_client.get(url, headers=_head(rider))).json()
    assert body["available"] is False and body["account_no"] is None
    # Chuyến chưa xong thì chưa có số tiền chốt, chưa đưa số tài khoản.
    trip.status, trip.completed_at = TripStatus.IN_PROGRESS, None
    await db.commit()
    assert (await api_client.get(url, headers=_head(rider))).json()["available"] is False


@pytest.mark.money
async def test_rut_tien_can_tai_khoan_va_bao_cho_ke_toan(api_client, db, tien_mat):
    """Đỏ khi số dư bị trừ mà không ai trong GoAn biết phải chuyển tiền cho tài xế."""
    from sqlalchemy import select

    driver, _ = await create_driver(db)
    wallet = DriverWallet(driver_id=driver.id, available_balance=Decimal("500000"))
    db.add(wallet)
    await db.commit()
    url = f"/api/v1/driver/drivers/{driver.id}/wallet/withdraw"
    r = await api_client.post(url, json={"amount": 200000}, headers=_head(driver))
    assert r.status_code == 409
    await db.refresh(wallet)
    assert wallet.available_balance == Decimal("500000")
    await api_client.put("/api/v1/drivers/me/bank-account", json=BANK, headers=_head(driver))
    r = await api_client.post(url, json={"amount": 200000}, headers=_head(driver))
    assert r.status_code == 200, r.text
    ticket = (await db.execute(select(SupportTicket))).scalar_one()
    assert ticket.subject == "Rút tiền 200.000đ"


async def test_so_tai_khoan_va_ten_go_sai_bi_tu_choi(api_client, db):
    driver, _ = await create_driver(db)
    for bad in ({"bank_bin": "111111"}, {"account_no": "12 ab/cd"}, {"account_name": "123 456"}):
        r = await api_client.put(
            "/api/v1/drivers/me/bank-account", json={**BANK, **bad}, headers=_head(driver)
        )
        assert r.status_code == 400, bad


POINT = {
    "type": "restaurant",
    "name": "Quán <b>Ba</b>",
    "address": "12 Lê Lợi",
    "lat": 10.776,
    "lng": 106.7,
}


async def test_tai_xe_tao_ma_khach_quet_dat_duoc_xe(api_client, db):
    driver, _ = await create_driver(db)
    r = await api_client.post(
        "/api/v1/driver/drivers/me/qr-points", json=POINT, headers=_head(driver)
    )
    assert r.status_code == 201, r.text
    token = r.json()["url"].rsplit("/", 1)[1]
    info = (await api_client.get(f"/api/v1/public/partners/qr/{token}?scan=true")).json()
    assert info["pickup"]["lat"] == 10.776 and info["type"] == "restaurant"
    page = await api_client.get(f"/t/q/{token}")
    assert f"goan://partner/{token}" in page.text
    # Tên quán do tài xế gõ, hiện trên trang mang tên GoAn.
    assert "<b>Ba</b>" not in page.text and "&lt;b&gt;Ba" in page.text
    poster = await api_client.get(f"/t/q/{token}/in")
    assert "<svg" in poster.text and "<b>Ba</b>" not in poster.text
    mine = (
        await api_client.get("/api/v1/driver/drivers/me/qr-points", headers=_head(driver))
    ).json()
    assert mine[0]["scans"] == 2  # một lần trong app, một lần bằng camera; lần in không tính


async def test_ma_gara_chi_tinh_cho_chuyen_dua_xe_di_viec(db):
    """Quét ở gara rồi đặt chuyến về nhà mà vẫn tính công cho gara là số liệu đối tác sai."""
    rider = await create_rider(db)
    gara = Partner(
        name="Gara A", type=PartnerType.GARAGE, qr_code_token="gara-a", lat=10.8, lng=106.66
    )
    db.add(gara)
    await db.commit()
    here, there = {"lat": 10.776, "lng": 106.7}, {"lat": 10.79, "lng": 106.68}
    token = {"restaurant_partner_qr_token": "gara-a"}
    nine = datetime.now(ZoneInfo(settings.LOCAL_TZ)).replace(hour=9, minute=0) + timedelta(days=1)
    ride, _ = await trips_service.create_trip(
        db, rider, TripCreate(pickup=here, dropoff=there, scheduled_at=nine, **token)
    )
    assert ride.restaurant_partner_id is None and ride.pickup_lat == 10.776
    job = {"type": "maintenance", "stop": {"lat": 10.8, "lng": 106.66}, "stop_address": "Gara A"}
    errand, _ = await trips_service.create_trip(
        db,
        await create_rider(db, phone="0911111119"),
        TripCreate(pickup=here, dropoff=here, scheduled_at=nine, errand=job, **token),
    )
    assert errand.restaurant_partner_id == gara.id and errand.pickup_lat == 10.776


@pytest.mark.security
async def test_chi_nguoi_tao_xoa_duoc_ma_va_ma_xoa_roi_thi_het_dung(api_client, db):
    driver, _ = await create_driver(db)
    other, _ = await create_driver(db, phone="0900000007", qr_token="khac")
    r = await api_client.post("/api/v1/drivers/me/qr-points", json=POINT, headers=_head(driver))
    pid, token = r.json()["id"], r.json()["url"].rsplit("/", 1)[1]
    url = f"/api/v1/drivers/me/qr-points/{pid}"
    assert (await api_client.delete(url, headers=_head(other))).status_code == 404
    assert (await api_client.delete(url, headers=_head(driver))).status_code == 204
    assert (await api_client.get(f"/api/v1/public/partners/qr/{token}")).status_code == 404
    assert "đã ngừng dùng" in (await api_client.get(f"/t/q/{token}")).text


@pytest.mark.security
async def test_tai_xe_chua_duyet_va_qua_so_luong_khong_tao_duoc(api_client, db, monkeypatch):
    driver, _ = await create_driver(db)
    monkeypatch.setattr(settings, "DRIVER_APPROVAL_REQUIRED", True)
    url = "/api/v1/drivers/me/qr-points"
    assert (await api_client.post(url, json=POINT, headers=_head(driver))).status_code == 403
    monkeypatch.setattr(settings, "DRIVER_APPROVAL_REQUIRED", False)
    monkeypatch.setattr(settings, "DRIVER_QR_POINTS_MAX", 1)
    assert (await api_client.post(url, json=POINT, headers=_head(driver))).status_code == 201
    assert (await api_client.post(url, json=POINT, headers=_head(driver))).status_code == 409


async def _two_drivers_and_qr_trip(db, redis):
    rider = await create_rider(db)
    owner, _ = await create_driver(db)
    near, _ = await create_driver(db, phone="0900000006", qr_token="gan")
    # Người khác đứng gần quán hơn người đã đưa mã.
    await redis.geoadd(DRIVER_GEO_KEY, (106.705, 10.780, str(owner.id)))
    await redis.geoadd(DRIVER_GEO_KEY, (106.7001, 10.7761, str(near.id)))
    point = Partner(type=PartnerType.RESTAURANT, name="Quán Ba", created_by_driver_id=owner.id)
    db.add(point)
    await db.flush()
    trip = await create_trip(db, rider, status=TripStatus.MATCHING)
    trip.restaurant_partner_id = point.id
    await db.commit()
    return owner, near, trip


async def test_nguoi_dua_ma_duoc_moi_truoc_roi_moi_toi_nguoi_khac(db, fake_redis):
    owner, near, trip = await _two_drivers_and_qr_trip(db, fake_redis)
    first = await matching.send_wave(db, fake_redis, trip)
    assert [d.driver_id for d in first] == [owner.id]
    await matching.decline_offer(fake_redis, trip.id, owner.id)
    second = await matching.send_wave(db, fake_redis, trip)
    assert [d.driver_id for d in second] == [near.id]


async def test_nguoi_dua_ma_dang_ban_thi_khach_khong_phai_cho(db, fake_redis):
    """Đỏ khi khách mất một lượt chờ cho người không thể nhận chuyến."""
    from app.core.constants import OnlineStatus

    owner, near, trip = await _two_drivers_and_qr_trip(db, fake_redis)
    owner_profile = await matching.users_repo.get_driver_profile_by_user(db, owner.id)
    owner_profile.online_status = OnlineStatus.ON_TRIP
    await db.commit()
    first = await matching.send_wave(db, fake_redis, trip)
    assert [d.driver_id for d in first] == [near.id]


async def test_tai_xe_mo_lai_app_thay_dung_chuyen_dang_chay(api_client, db):
    """Đỏ khi tài xế thoát ra màn hình chính rồi quay lại mà app không đưa về chuyến đang chở khách."""
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    url = "/api/v1/driver/trips/driving"
    r = await api_client.get(url, headers=_head(driver))
    assert r.status_code == 200 and r.json() is None
    await create_trip(db, rider, driver, status=TripStatus.COMPLETED)
    running = await create_trip(db, rider, driver, status=TripStatus.IN_PROGRESS)
    assert (await api_client.get(url, headers=_head(driver))).json()["id"] == str(running.id)


async def _ops_points(db, api_client):
    """Hai tài xế, mỗi người một mã; mã của người thứ hai có một chuyến xong và một chuyến huỷ."""
    a, _ = await create_driver(db)
    b, _ = await create_driver(db, phone="0900000008", qr_token="hai")
    ids = []
    for who, name in ((a, "Quán Một"), (b, "Quán Hai 100%")):
        r = await api_client.post(
            "/api/v1/driver/drivers/me/qr-points", json={**POINT, "name": name}, headers=_head(who)
        )
        ids.append(r.json()["id"])
    rider = await create_rider(db)
    for status in (TripStatus.COMPLETED, TripStatus.CANCELLED_BY_RIDER):
        trip = await create_trip(db, rider, b, status=status)
        trip.restaurant_partner_id = uuid.UUID(ids[1])
    await db.commit()
    return a, b, ids


async def test_console_liet_ke_ma_dung_so_chuyen_va_loc_duoc(api_client, db):
    """Chuyến huỷ mà vẫn đếm là khen nhầm quán, và là căn cứ sai khi trả hoa hồng sau này."""
    _, b, ids = await _ops_points(db, api_client)
    staff = await staff_headers(db, api_client, roles=["partner_manager"])
    url = "/api/v1/ops/qr-points"
    got = (await api_client.get(url, params={"sort": "trips"}, headers=staff)).json()
    assert [(p["id"], p["trips"]) for p in got["items"]] == [(ids[1], 1), (ids[0], 0)]
    assert b.phone not in str(got)  # số điện thoại phải che
    # "%" là ký tự đại diện của LIKE: không thoát thì tìm "0%" ra tất cả.
    hit = (await api_client.get(url, params={"q": "0%"}, headers=staff)).json()
    assert hit["total"] == 1 and hit["items"][0]["id"] == ids[1]


@pytest.mark.security
async def test_console_ngung_ma_thi_khach_quet_khong_dung_duoc(api_client, db, monkeypatch):
    a, _, ids = await _ops_points(db, api_client)
    staff = await staff_headers(db, api_client, roles=["partner_manager"])
    url = f"/api/v1/ops/qr-points/{ids[0]}"
    body = {"name": "  Quán Đúng Tên ", "address": "12 Trần Phú", "active": False}
    r = await api_client.put(url, json=body, headers=staff)
    assert r.status_code == 200 and r.json()["name"] == "Quán Đúng Tên", r.text
    token = r.json()["print_url"].split("/")[-2]
    assert (await api_client.get(f"/api/v1/public/partners/qr/{token}")).status_code == 404
    listed = (await api_client.get("/api/v1/ops/qr-points", headers=staff)).json()
    assert [p["id"] for p in listed["items"]] == [ids[1]]

    # Bật lại không được là đường lách trần số mã của tài xế.
    await api_client.post("/api/v1/driver/drivers/me/qr-points", json=POINT, headers=_head(a))
    monkeypatch.setattr(settings, "DRIVER_QR_POINTS_MAX", 1)
    again = await api_client.put(url, json={**body, "active": True}, headers=staff)
    assert again.status_code == 409
    monkeypatch.setattr(settings, "DRIVER_QR_POINTS_MAX", 20)
    assert (await api_client.put(url, json={**body, "active": True}, headers=staff)).is_success
    assert (await api_client.get(f"/api/v1/public/partners/qr/{token}")).status_code == 200


@pytest.mark.security
async def test_khong_co_quyen_doi_tac_thi_khong_xem_khong_sua_duoc_ma(api_client, db):
    _, _, ids = await _ops_points(db, api_client)
    body = {"name": "Quán", "address": "12 Trần Phú", "active": False}
    other = await staff_headers(db, api_client, roles=["finance_accountant"])
    assert (await api_client.get("/api/v1/ops/qr-points", headers=other)).status_code == 403
    # Kiểm toán chỉ được đọc.
    look = await staff_headers(db, api_client, roles=["auditor"], email="kt@goan.vn")
    assert (await api_client.get("/api/v1/ops/qr-points", headers=look)).status_code == 200
    r = await api_client.put(f"/api/v1/ops/qr-points/{ids[0]}", json=body, headers=look)
    assert r.status_code == 403
