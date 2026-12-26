"""Biên bản giao/nhận xe, đặt hộ (PIN), phí chờ, SOS và link theo dõi."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.constants import TripStatus
from app.core.exceptions import AppError, ConflictError
from app.core.security import create_access_token
from app.domains.safety import service as safety_service
from app.domains.safety.models import SafetyAlert
from app.domains.safety.schemas import HandoverSubmit
from app.domains.support.models import SupportTicket
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from tests.conftest import create_driver, create_rider, create_trip
from tests.domains.test_iam import staff_headers

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 4096


@pytest.fixture(autouse=True)
def kho_anh(tmp_path, monkeypatch):
    monkeypatch.setattr(safety_service, "PHOTO_ROOT", tmp_path / "handover")


@pytest.fixture
def sent(monkeypatch) -> list[tuple[str, str]]:
    from app.integrations import sms

    box: list[tuple[str, str]] = []

    async def _fake(phone: str, text: str) -> None:
        box.append((phone, text))

    monkeypatch.setattr(sms, "send_text", _fake)
    return box


@pytest.fixture
def bat_bien_ban(monkeypatch):
    monkeypatch.setattr(settings, "HANDOVER_REQUIRED", True)


def _auth(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role.value)}"}


async def _arrived_trip(db, rider, driver, *, waited_min: int = 0):
    trip = await create_trip(db, rider, driver)
    trip.driver_arrived_at = datetime.now(timezone.utc) - timedelta(minutes=waited_min)
    await db.commit()
    return trip


async def _handover(db, trip, driver, phase: str, n: int = 4):
    keys = [await safety_service.save_photo(trip, driver, "image/jpeg", JPEG) for _ in range(n)]
    return await safety_service.submit_handover(
        db,
        trip,
        driver,
        HandoverSubmit(phase=phase, photo_keys=keys, odometer_km=52000, fuel_level="1/2"),
    )


async def _ride_to_dropoff(db, trip):
    now = datetime.now(timezone.utc)
    await trips_repo.add_gps_log(db, trip.id, 10.776, 106.700, now)
    await trips_repo.add_gps_log(db, trip.id, 10.800, 106.660, now + timedelta(seconds=1))
    await db.commit()


# --- Biên bản giao/nhận xe ----------------------------------------------------------


async def test_chua_co_bien_ban_nhan_xe_thi_khong_bat_dau_duoc(db, bat_bien_ban):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver)
    with pytest.raises(ConflictError, match="biên bản nhận xe"):
        await trips_service.verify_qr(db, trip, rider, "qr-token-test")
    await _handover(db, trip, driver, "pickup")
    await trips_service.verify_qr(db, trip, rider, "qr-token-test")
    assert trip.status is TripStatus.IN_PROGRESS


async def test_chua_co_bien_ban_tra_xe_thi_khong_ket_thuc_duoc(db, bat_bien_ban):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver)
    await _handover(db, trip, driver, "pickup")
    await trips_service.verify_qr(db, trip, rider, "qr-token-test")
    await _ride_to_dropoff(db, trip)
    with pytest.raises(ConflictError, match="biên bản trả xe"):
        await trips_service.complete_trip(db, trip, driver, lat=10.800, lng=106.660)
    await _handover(db, trip, driver, "dropoff")
    result = await trips_service.complete_trip(db, trip, driver, lat=10.800, lng=106.660)
    assert result.trip.status is TripStatus.COMPLETED


async def test_bien_ban_can_du_anh_va_anh_phai_cua_chinh_chuyen(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver)
    with pytest.raises(AppError, match="ít nhất"):
        await _handover(db, trip, driver, "pickup", n=2)

    other = await _arrived_trip(db, await create_rider(db, phone="0900000077"), driver)
    foreign = [await safety_service.save_photo(other, driver, "image/jpeg", JPEG) for _ in range(4)]
    with pytest.raises(AppError, match="không thuộc chuyến"):
        await safety_service.submit_handover(
            db, trip, driver, HandoverSubmit(phase="pickup", photo_keys=foreign)
        )


async def test_chua_bao_da_toi_thi_chua_lap_bien_ban_nhan_xe(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver)
    keys = [await safety_service.save_photo(trip, driver, "image/jpeg", JPEG) for _ in range(4)]
    with pytest.raises(ConflictError, match="Đã tới điểm đón"):
        await safety_service.submit_handover(
            db, trip, driver, HandoverSubmit(phase="pickup", photo_keys=keys)
        )


async def test_khach_khieu_nai_bien_ban_tra_xe_mo_phieu_ho_tro(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver)
    await _handover(db, trip, driver, "pickup")
    await trips_service.verify_qr(db, trip, rider, "qr-token-test")
    await _handover(db, trip, driver, "dropoff")

    with pytest.raises(AppError, match="Ghi rõ"):
        await safety_service.respond_handover(db, trip, rider, "dropoff", False, None)
    out = await safety_service.respond_handover(
        db, trip, rider, "dropoff", False, "Vết trầy mới cửa sau phải"
    )
    assert out.rider_status == "disputed"
    ticket = (await db.execute(select(SupportTicket))).scalar_one()
    assert ticket.trip_id == trip.id
    with pytest.raises(ConflictError):
        await safety_service.respond_handover(db, trip, rider, "dropoff", True, None)


async def test_anh_bien_ban_chi_xem_duoc_bang_link_ky_han(db, api_client):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver)
    up = await api_client.post(
        f"/api/v1/driver/trips/{trip.id}/handover/photos",
        files={"file": ("a.jpg", JPEG, "image/jpeg")},
        headers=_auth(driver),
    )
    assert up.status_code == 201, up.text
    path = "/" + up.json()["url"].split("://", 1)[1].split("/", 1)[1]
    ok = await api_client.get(path)
    assert ok.status_code == 200 and ok.content == JPEG
    tampered = path.replace("s=", "s=0")
    assert (await api_client.get(tampered)).status_code in (403, 404)

    # Khách lạ không xem được biên bản của chuyến người khác.
    stranger = await create_rider(db, phone="0900000099")
    r = await api_client.get(f"/api/v1/rider/trips/{trip.id}/handover", headers=_auth(stranger))
    assert r.status_code == 403


# --- Phí chờ -------------------------------------------------------------------------


async def test_phi_cho_tinh_sau_phan_mien_phi_va_ve_tai_xe(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver, waited_min=settings.WAIT_FREE_MINUTES + 15)
    await trips_service.verify_qr(db, trip, rider, "qr-token-test")
    assert trip.waiting_minutes == 15
    assert trip.waiting_fee == settings.WAIT_FEE_PER_MINUTE * 15

    await _ride_to_dropoff(db, trip)
    result = await trips_service.complete_trip(db, trip, driver, lat=10.800, lng=106.660)
    assert result.fare.waiting_fee == trip.waiting_fee
    no_wait = result.fare.final_fare - result.fare.waiting_fee - result.fare.pickup_surcharge
    assert (
        result.fare.driver_payout
        == (no_wait * settings.DRIVER_FARE_SHARE).quantize(Decimal("1"))
        + result.fare.pickup_surcharge
        + result.fare.waiting_fee
    )


async def test_phi_cho_co_tran(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver, waited_min=600)
    await trips_service.verify_qr(db, trip, rider, "qr-token-test")
    assert trip.waiting_minutes == settings.WAIT_MAX_BILLABLE_MINUTES


async def test_cho_trong_thoi_gian_mien_phi_khong_tinh_tien(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver, waited_min=settings.WAIT_FREE_MINUTES - 1)
    await trips_service.verify_qr(db, trip, rider, "qr-token-test")
    assert trip.waiting_fee == 0


# --- Đặt hộ người khác ----------------------------------------------------------------


@pytest.mark.api
async def test_dat_ho_nguoi_di_nhan_pin_tai_xe_nhap_pin_de_bat_dau(db, api_client, sent):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    r = await api_client.post(
        "/api/v1/rider/trips",
        json={
            "pickup": {"lat": 10.776, "lng": 106.700},
            "dropoff": {"lat": 10.800, "lng": 106.660},
            "passenger_name": "Minh",
            "passenger_phone": "0912 345 678",
        },
        headers=_auth(rider),
    )
    assert r.status_code == 201, r.text
    body = r.json()["trip"]
    assert body["passenger_phone"] == "0912345678"
    assert "passenger_pin" not in body  # tài xế không đọc được mã qua API chuyến

    trip = await trips_repo.get_trip(db, __import__("uuid").UUID(body["id"]))
    assert (
        sent
        and sent[0][0] == "0912345678"
        and trip.passenger_pin in sent[0][1]
        and "/t/" in sent[0][1]
    )

    trip.driver_id, trip.status = driver.id, TripStatus.DRIVER_ARRIVING
    trip.driver_arrived_at = datetime.now(timezone.utc)
    await db.commit()
    p = await api_client.get(f"/api/v1/rider/trips/{trip.id}/passenger", headers=_auth(rider))
    assert p.json()["pin"] == trip.passenger_pin
    wrong = "0000" if trip.passenger_pin != "0000" else "1111"
    bad = await api_client.post(
        f"/api/v1/driver/trips/{trip.id}/verify-pin", json={"pin": wrong}, headers=_auth(driver)
    )
    assert bad.status_code == 409 and "Còn" in bad.text
    ok = await api_client.post(
        f"/api/v1/driver/trips/{trip.id}/verify-pin",
        json={"pin": trip.passenger_pin},
        headers=_auth(driver),
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "in_progress"


async def test_pin_sai_qua_nhieu_lan_thi_khoa(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver)
    trip.passenger_phone, trip.passenger_pin = "0912345678", "4821"
    await db.commit()
    for _ in range(settings.PASSENGER_PIN_MAX_ATTEMPTS):
        with pytest.raises(ConflictError):
            await trips_service.verify_passenger_pin(db, trip, driver, "0000")
    with pytest.raises(ConflictError, match="quá nhiều"):
        await trips_service.verify_passenger_pin(db, trip, driver, "4821")


async def test_chuyen_khong_dat_ho_thi_khong_dung_pin(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _arrived_trip(db, rider, driver)
    with pytest.raises(ConflictError, match="quét mã QR"):
        await trips_service.verify_passenger_pin(db, trip, driver, "1234")


# --- SOS và link theo dõi ------------------------------------------------------------------


@pytest.mark.api
async def test_sos_bao_ve_console_nhan_nguoi_than_va_console_xu_ly(db, api_client, sent):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver, status=TripStatus.IN_PROGRESS, qr_verified=True)

    r = await api_client.post(
        f"/api/v1/rider/trips/{trip.id}/sos",
        json={"lat": 10.78, "lng": 106.69, "emergency_phone": "0987654321"},
        headers=_auth(rider),
    )
    assert r.status_code == 200, r.text
    assert r.json()["emergency_notified"] is True and "/t/" in r.json()["share_url"]
    assert sent[0][0] == "0987654321" and "SOS" in sent[0][1]

    # Bấm lại không tạo thêm cảnh báo.
    again = await api_client.post(
        f"/api/v1/rider/trips/{trip.id}/sos", json={}, headers=_auth(rider)
    )
    assert again.json()["alert_id"] == r.json()["alert_id"]
    assert len((await db.execute(select(SafetyAlert))).scalars().all()) == 1

    # Tài xế cũng bấm được SOS.
    d = await api_client.post(f"/api/v1/driver/trips/{trip.id}/sos", json={}, headers=_auth(driver))
    assert d.status_code == 200

    headers = await staff_headers(db, api_client, roles=["super_admin"])
    summary = await api_client.get("/api/v1/ops/safety/summary", headers=headers)
    assert summary.json()["open"] == 2
    alerts = (await api_client.get("/api/v1/ops/safety/alerts", headers=headers)).json()
    alert_id = r.json()["alert_id"]
    assert any(a["id"] == alert_id and a["raised_by_role"] == "rider" for a in alerts)

    ack = await api_client.post(
        f"/api/v1/ops/safety/alerts/{alert_id}/acknowledge", json={}, headers=headers
    )
    assert ack.json()["status"] == "acknowledged"
    no_note = await api_client.post(
        f"/api/v1/ops/safety/alerts/{alert_id}/resolve", json={}, headers=headers
    )
    assert no_note.status_code == 409
    done = await api_client.post(
        f"/api/v1/ops/safety/alerts/{alert_id}/resolve",
        json={"note": "Đã gọi khách, an toàn"},
        headers=headers,
    )
    assert done.json()["status"] == "resolved"


@pytest.mark.api
async def test_link_theo_doi_khong_lo_so_dien_thoai_va_het_han(db, api_client):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver, status=TripStatus.IN_PROGRESS, qr_verified=True)
    link = (
        await api_client.post(f"/api/v1/rider/trips/{trip.id}/share-link", headers=_auth(rider))
    ).json()["url"]
    token = link.rsplit("/t/", 1)[1]

    page = await api_client.get(f"/t/{token}")
    assert page.status_code == 200 and "Theo dõi chuyến" in page.text
    data = (await api_client.get(f"/api/v1/public/track/{token}")).json()
    assert data["live"] is True and data["driver"]["name"] == "Tài xế Test"
    assert driver.phone not in str(data) and rider.phone not in str(data)

    trip.status = TripStatus.COMPLETED
    trip.completed_at = datetime.now(timezone.utc) - timedelta(
        minutes=settings.SHARE_LINK_GRACE_MINUTES + 1
    )
    await db.commit()
    assert (await api_client.get(f"/api/v1/public/track/{token}")).status_code == 404
    assert (await api_client.get("/api/v1/public/track/doan-bua")).status_code == 404


async def test_sos_sau_chuyen_qua_lau_thi_tu_choi(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver, status=TripStatus.COMPLETED)
    trip.completed_at = datetime.now(timezone.utc) - timedelta(hours=3)
    await db.commit()
    with pytest.raises(ConflictError, match="113"):
        await safety_service.raise_sos(
            db, trip, rider, lat=None, lng=None, note=None, emergency_phone=None
        )
