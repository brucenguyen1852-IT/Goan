"""Hẹn giờ, địa chỉ quen, chế độ về nhà của tài xế, nộp công nợ qua chuyển khoản."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.constants import TripStatus
from app.core.exceptions import AppError, ConflictError
from app.core.security import create_access_token
from app.domains.matching import service as matching_service
from app.domains.payments import service as payments_service
from app.domains.payments.models import DriverWallet, WalletTransaction
from app.domains.trips import service as trips_service
from app.domains.trips.schemas import TripCreate
from app.redis_client import DRIVER_GEO_KEY
from tests.conftest import create_driver, create_rider


def _auth(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role.value)}"}


def _payload(at: datetime | None = None, key: str | None = None) -> TripCreate:
    return TripCreate(
        pickup={"lat": 10.776, "lng": 106.700},
        dropoff={"lat": 10.800, "lng": 106.660},
        scheduled_at=at,
        idempotency_key=key,
    )


# --- Hẹn giờ ---------------------------------------------------------------


async def test_hen_gio_phai_du_xa_va_khong_qua_7_ngay(db):
    rider = await create_rider(db)
    now = datetime.now(timezone.utc)
    with pytest.raises(AppError, match="ít nhất"):
        await trips_service.create_trip(db, rider, _payload(now + timedelta(minutes=10)))
    with pytest.raises(AppError, match="tối đa"):
        await trips_service.create_trip(db, rider, _payload(now + timedelta(days=9)))
    trip, _ = await trips_service.create_trip(db, rider, _payload(now + timedelta(hours=3)))
    assert trip.status is TripStatus.REQUESTED and trips_service.is_future_scheduled(trip)


async def test_co_chuyen_hen_van_dat_duoc_chuyen_di_ngay(db):
    rider = await create_rider(db)
    now = datetime.now(timezone.utc)
    await trips_service.create_trip(db, rider, _payload(now + timedelta(hours=3), "a"))
    await trips_service.create_trip(db, rider, _payload(None, "b"))


async def test_toi_da_so_chuyen_hen(db):
    rider = await create_rider(db)
    now = datetime.now(timezone.utc)
    for i in range(settings.MEMBER_TIERS[0].scheduled_trips):
        await trips_service.create_trip(db, rider, _payload(now + timedelta(hours=2 + i), f"k{i}"))
    with pytest.raises(ConflictError, match="chuyến hẹn"):
        await trips_service.create_trip(db, rider, _payload(now + timedelta(hours=8), "k9"))


@pytest.mark.api
async def test_dat_hen_qua_api_chua_tim_tai_xe(db, api_client):
    rider = await create_rider(db)
    at = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    r = await api_client.post(
        "/api/v1/rider/trips",
        json={
            "pickup": {"lat": 10.776, "lng": 106.700},
            "dropoff": {"lat": 10.800, "lng": 106.660},
            "scheduled_at": at,
        },
        headers=_auth(rider),
    )
    assert r.status_code == 201, r.text
    assert r.json()["trip"]["status"] == "requested" and r.json()["trip"]["scheduled_at"]


async def test_toi_gio_hen_thi_bat_dau_tim_tai_xe(db, fake_redis):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    await fake_redis.geoadd(DRIVER_GEO_KEY, [106.700, 10.776, str(driver.id)])
    trip, _ = await trips_service.create_trip(
        db, rider, _payload(datetime.now(timezone.utc) + timedelta(hours=2))
    )
    assert await trips_service.dispatch_due_scheduled(db, fake_redis) == 0  # còn xa
    trip.scheduled_at = datetime.now(timezone.utc) + timedelta(minutes=15)
    await db.commit()
    assert await trips_service.dispatch_due_scheduled(db, fake_redis) == 1
    assert trip.status is TripStatus.MATCHING


async def test_chua_co_tai_xe_va_con_truoc_gio_hen_thi_cho_phut_sau(db, fake_redis):
    rider = await create_rider(db)
    trip, _ = await trips_service.create_trip(
        db, rider, _payload(datetime.now(timezone.utc) + timedelta(hours=2))
    )
    trip.scheduled_at = datetime.now(timezone.utc) + timedelta(minutes=15)
    await db.commit()
    assert await trips_service.dispatch_due_scheduled(db, fake_redis) == 0
    assert trip.status is TripStatus.REQUESTED


# --- Địa chỉ quen ------------------------------------------------------------


@pytest.mark.api
async def test_dia_chi_quen_nha_chi_mot_cho_va_xoa_duoc(db, api_client):
    rider = await create_rider(db)
    h = _auth(rider)
    body = {
        "kind": "home",
        "label": "Nhà",
        "address": "Kiệt 42 Nguyễn Văn Linh",
        "lat": 16.06,
        "lng": 108.21,
    }
    a = await api_client.post("/api/v1/rider/places", json=body, headers=h)
    b = await api_client.post(
        "/api/v1/rider/places", json={**body, "address": "Nhà mới"}, headers=h
    )
    assert a.json()["id"] == b.json()["id"]
    await api_client.post(
        "/api/v1/rider/places", json={**body, "kind": "other", "label": "Quán quen"}, headers=h
    )
    rows = (await api_client.get("/api/v1/rider/places", headers=h)).json()
    assert [r["kind"] for r in rows] == ["home", "other"] and rows[0]["address"] == "Nhà mới"
    other = await create_rider(db, phone="0900000088")
    assert (
        await api_client.delete(f"/api/v1/rider/places/{rows[1]['id']}", headers=_auth(other))
    ).status_code == 404
    assert (
        await api_client.delete(f"/api/v1/rider/places/{rows[1]['id']}", headers=h)
    ).status_code == 204


# --- Chế độ về nhà --------------------------------------------------------------


@pytest.mark.api
async def test_che_do_ve_nha_loc_cuoc_va_gioi_han_luot(db, api_client, fake_redis):
    driver, profile = await create_driver(db)
    h = _auth(driver)
    assert (
        await api_client.post(
            "/api/v1/driver/drivers/me/home-mode", json={"radius_km": 3}, headers=h
        )
    ).status_code == 409
    await api_client.put(
        "/api/v1/driver/drivers/me/home",
        json={"lat": 10.800, "lng": 106.660, "address": "Nhà"},
        headers=h,
    )
    on = await api_client.post(
        "/api/v1/driver/drivers/me/home-mode", json={"radius_km": 3}, headers=h
    )
    assert (
        on.json()["radius_km"] == 3
        and on.json()["uses_left"] == settings.HOME_MODE_USES_PER_DAY - 1
    )
    await db.refresh(profile)

    await fake_redis.geoadd(DRIVER_GEO_KEY, [106.700, 10.776, str(driver.id)])
    near_home = await matching_service.find_nearby_drivers(
        db, fake_redis, lat=10.776, lng=106.700, dropoff_lat=10.801, dropoff_lng=106.661
    )
    far = await matching_service.find_nearby_drivers(
        db, fake_redis, lat=10.776, lng=106.700, dropoff_lat=10.900, dropoff_lng=106.900
    )
    assert [d.driver_id for d in near_home] == [driver.id] and far == []

    await api_client.post(
        "/api/v1/driver/drivers/me/home-mode", json={"radius_km": None}, headers=h
    )
    for _ in range(settings.HOME_MODE_USES_PER_DAY - 1):
        await api_client.post(
            "/api/v1/driver/drivers/me/home-mode", json={"radius_km": 2}, headers=h
        )
        await api_client.post(
            "/api/v1/driver/drivers/me/home-mode", json={"radius_km": None}, headers=h
        )
    over = await api_client.post(
        "/api/v1/driver/drivers/me/home-mode", json={"radius_km": 2}, headers=h
    )
    assert over.status_code == 409 and "đủ" in over.text


# --- Nộp công nợ qua chuyển khoản -------------------------------------------------


@pytest.mark.api
async def test_nop_cong_no_vietqr_tu_khop_va_khong_cong_trung(db, api_client, monkeypatch):
    monkeypatch.setattr(settings, "BANK_BIN", "970436")
    monkeypatch.setattr(settings, "BANK_ACCOUNT_NO", "0123456789")
    monkeypatch.setattr(settings, "BANK_ACCOUNT_NAME", "CONG TY GOAN")
    monkeypatch.setattr(settings, "BANK_WEBHOOK_KEY", "khoa-bi-mat")
    driver, _ = await create_driver(db)
    db.add(
        DriverWallet(
            driver_id=driver.id, available_balance=Decimal("-384000"), pending_balance=Decimal("0")
        )
    )
    await db.commit()

    info = (
        await api_client.get("/api/v1/driver/drivers/me/debt-payment", headers=_auth(driver))
    ).json()
    assert (
        info["debt"] == "384000" and info["configured"] and "img.vietqr.io" in info["qr_image_url"]
    )
    note = info["transfer_note"]

    hook = {
        "id": 991,
        "transferType": "in",
        "transferAmount": 384000,
        "content": f"NGUYEN VAN A {note} CK",
    }
    bad = await api_client.post(
        "/api/v1/public/bank-webhook", json=hook, headers={"Authorization": "Apikey sai"}
    )
    assert bad.status_code == 403
    ok = await api_client.post(
        "/api/v1/public/bank-webhook", json=hook, headers={"Authorization": "Apikey khoa-bi-mat"}
    )
    assert ok.json()["matched"] is True
    again = await api_client.post(
        "/api/v1/public/bank-webhook", json=hook, headers={"Authorization": "Apikey khoa-bi-mat"}
    )
    assert again.json().get("duplicate") is True
    assert await payments_service.driver_balance(db, driver.id) == 0
    assert len((await db.execute(select(WalletTransaction))).scalars().all()) == 1


@pytest.mark.api
async def test_xe_luu_o_ho_so_va_theo_chuyen_de_tai_xe_biet_xe_nao(db, api_client):
    """Tài xế phải biết xe sẽ lái (số tự động hay số sàn) trước khi nhận; đổi máy khách không mất xe."""
    rider = await create_rider(db)
    h = _auth(rider)
    r = await api_client.put(
        "/api/v1/rider/users/me",
        json={
            "vehicle_model": "Mazda CX-5",
            "vehicle_plate": "43a-123.45",
            "vehicle_gearbox": "auto",
        },
        headers=h,
    )
    assert r.status_code == 200 and r.json()["vehicle_plate"] == "43A-123.45"
    at = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    body = {
        "pickup": {"lat": 10.776, "lng": 106.700},
        "dropoff": {"lat": 10.800, "lng": 106.660},
        "scheduled_at": at,
    }
    trip = (await api_client.post("/api/v1/rider/trips", json=body, headers=h)).json()["trip"]
    assert (trip["vehicle_model"], trip["vehicle_plate"], trip["vehicle_gearbox"]) == (
        "Mazda CX-5",
        "43A-123.45",
        "auto",
    )
    # Gửi kèm xe khác lúc đặt thì chuyến dùng xe đó, hồ sơ giữ nguyên.
    body2 = {
        **body,
        "scheduled_at": (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat(),
        "vehicle": {"model": "Kia Morning", "plate": "43B-999.99", "gearbox": "manual"},
    }
    trip2 = (await api_client.post("/api/v1/rider/trips", json=body2, headers=h)).json()["trip"]
    assert trip2["vehicle_gearbox"] == "manual"
    assert (await api_client.get("/api/v1/rider/users/me", headers=h)).json()[
        "vehicle_model"
    ] == "Mazda CX-5"
