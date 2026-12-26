"""Các chỗ chuyến từng bị kẹt giữa đường, không đi tiếp được từ lúc nhận tới lúc kết thúc."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.constants import OnlineStatus, TripStatus
from app.core.exceptions import ConflictError, FarFromDropoffError, PermissionDeniedError
from app.core.security import create_access_token
from app.domains.fraud import guards as fraud_guards
from app.domains.fraud.models import FraudReviewQueue
from app.domains.matching import service as matching
from app.domains.trips import service as trips_service
from app.domains.trips.models import TripGpsLog
from app.redis_client import TRIP_OFFER_KEY
from tests.conftest import create_driver, create_rider, create_trip


def _head(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role.value)}"}


async def _pair(db, status, **kw):
    rider = await create_rider(db)
    driver, profile = await create_driver(db, qr_token="ma-hien-tai")
    trip = await create_trip(db, rider, driver, status=status, **kw)
    trip.matched_at = datetime.now(timezone.utc) - timedelta(minutes=40)
    await db.commit()
    return rider, driver, profile, trip


@pytest.mark.money
async def test_ket_thuc_xa_diem_den_phai_noi_ly_do_va_vao_hang_cho(db):
    """Chặn cứng là chuyến kẹt mãi; cho qua không dấu vết thì tài xế bấm kết thúc ở đâu cũng được."""
    _, driver, _, trip = await _pair(
        db,
        TripStatus.IN_PROGRESS,
        started_at=datetime.now(timezone.utc) - timedelta(minutes=20),
        qr_verified=True,
    )
    far = {"lat": trip.dropoff_lat + 0.02, "lng": trip.dropoff_lng}
    for blank in (None, "  "):
        with pytest.raises(FarFromDropoffError):
            await trips_service.complete_trip(db, trip, driver, **far, far_reason=blank)
    assert trip.status is TripStatus.IN_PROGRESS

    done = await trips_service.complete_trip(
        db, trip, driver, **far, far_reason="Khách đổi điểm đến"
    )
    assert done.trip.status is TripStatus.COMPLETED
    item = (await db.execute(select(FraudReviewQueue))).scalars().one()
    assert item.details["reason_given"] == "Khách đổi điểm đến"
    assert await fraud_guards.has_payout_hold(db, driver.id)


async def test_tai_xe_dung_cho_lau_khach_van_quet_duoc_ma(db, monkeypatch):
    """Điểm GPS cũ quá hạn thì máy chủ dùng vị trí hồ sơ; vị trí đó phải là chỗ đón, không phải chỗ nhận."""
    monkeypatch.setattr(settings, "QR_REQUIRE_DRIVER_NEAR_PICKUP", True)
    rider, driver, profile, trip = await _pair(db, TripStatus.DRIVER_ARRIVING)
    profile.current_lat, profile.current_lng = trip.pickup_lat + 0.05, trip.pickup_lng
    await db.commit()
    await trips_service.record_gps_ping(db, trip, driver, trip.pickup_lat, trip.pickup_lng, None)
    log = (await db.execute(select(TripGpsLog))).scalars().one()
    log.recorded_at = datetime.now(timezone.utc) - timedelta(minutes=15)
    await db.commit()

    await trips_service.verify_qr(db, trip, rider, "ma-hien-tai")
    assert trip.status is TripStatus.IN_PROGRESS


async def test_diem_gps_gui_bu_khong_keo_vi_tri_lui_lai(db):
    """Có sóng lại, app gửi bù điểm cũ sau điểm mới: xe trên bản đồ khách không được chạy lùi."""
    _, driver, profile, trip = await _pair(db, TripStatus.DRIVER_ARRIVING)
    now = datetime.now(timezone.utc)
    await trips_service.record_gps_ping(db, trip, driver, 10.7760, 106.7000, now)
    await trips_service.record_gps_ping(
        db, trip, driver, 10.7750, 106.7000, now - timedelta(minutes=5)
    )
    assert profile.current_lat == 10.7760


@pytest.mark.security
async def test_may_mat_ma_qr_lay_lai_dung_ma_dang_dung(api_client, db):
    """Mất mã trên máy là khách không có gì để quét và chuyến đứng lại ở điểm đón."""
    rider, driver, profile, trip = await _pair(db, TripStatus.DRIVER_ARRIVING)
    url = f"/api/v1/driver/trips/{trip.id}/meet-code"
    assert (await api_client.get(url, headers=_head(driver))).json() == {"qr_token": "ma-hien-tai"}
    # Khách mà đọc được mã qua API thì khỏi cần gặp tài xế.
    assert (await api_client.get(url, headers=_head(rider))).status_code == 403
    stranger, _ = await create_driver(db, phone="0900000077", qr_token="nguoi-la")
    assert (await api_client.get(url, headers=_head(stranger))).status_code == 403

    profile.active_qr_token = None
    await db.commit()
    code = (await api_client.get(url, headers=_head(driver))).json()["qr_token"]
    await trips_service.verify_qr(db, trip, rider, code)
    assert trip.status is TripStatus.IN_PROGRESS
    with pytest.raises(ConflictError):
        await trips_service.meet_code(db, trip, driver)


async def test_dang_co_chuyen_thi_khong_hien_loi_moi_khac(api_client, db, fake_redis):
    """Lời mời chen lên giữa chuyến kéo tài xế ra khỏi màn chuyến đang chạy."""
    rider = await create_rider(db)
    driver, profile = await create_driver(db)
    trip = await create_trip(db, rider, status=TripStatus.MATCHING)
    await fake_redis.sadd(TRIP_OFFER_KEY.format(trip_id=trip.id), str(driver.id))
    url = "/api/v1/driver/matching/offers"
    assert len((await api_client.get(url, headers=_head(driver))).json()) == 1
    profile.online_status = OnlineStatus.ON_TRIP
    await db.commit()
    assert (await api_client.get(url, headers=_head(driver))).json() == []


async def test_bam_nhan_lai_vi_mat_song_thi_van_la_chuyen_cua_minh(db, fake_redis):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    other, _ = await create_driver(db, phone="0900000078", qr_token="khac")
    trip = await create_trip(db, rider, status=TripStatus.MATCHING)
    await fake_redis.sadd(TRIP_OFFER_KEY.format(trip_id=trip.id), str(driver.id), str(other.id))
    await matching.accept_offer(db, fake_redis, trip, driver.id)
    again = await matching.accept_offer(db, fake_redis, trip, driver.id)
    assert again.driver_id == driver.id and again.status is TripStatus.DRIVER_ARRIVING
    with pytest.raises((ConflictError, PermissionDeniedError)):
        await matching.accept_offer(db, fake_redis, trip, other.id)
